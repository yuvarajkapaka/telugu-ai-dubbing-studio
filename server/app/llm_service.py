from collections.abc import Awaitable, Callable
import json
import logging
import re
from typing import Any

import httpx

from .config import Settings

logger = logging.getLogger(__name__)


def translation_instruction(target_language: str) -> str:
    return (
        f"Translate the following dialogue into {target_language}. Preserve the original "
        "meaning, character names, and conversational tone. Return only the translated "
        "dialogue, without explanations."
    )


class LLMIntegrationError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


HttpClientFactory = Callable[..., Awaitable[httpx.AsyncClient]]


class LLMTranslationService:
    def __init__(
        self,
        settings: Settings,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
    ) -> None:
        self.settings = settings
        self.client_factory = client_factory

    async def translate(self, dialogue: str, target_language: str = "Telugu") -> str:
        provider = self.settings.llm_provider.strip().lower()
        if provider == "groq":
            return await self._translate_with_groq(dialogue, target_language)
        if provider == "gemini":
            return await self._translate_with_gemini(dialogue, target_language)
        raise LLMIntegrationError("Unsupported LLM provider.", status_code=400)

    async def translate_batch(
        self,
        segments: list[dict[str, Any]],
        target_language: str = "Telugu",
    ) -> list[dict[str, Any]]:
        """Translate multiple dialogue segments in a single context-aware request with structured output."""
        if not segments:
            return []

        items_for_prompt = []
        for s in segments:
            item: dict[str, Any] = {
                "id": s["id"],
                "speaker_id": s.get("speaker_id", "speaker-1"),
                "slot_seconds": round(float(s.get("slot_duration", 5.0)), 2),
                "target_words": s.get("target_words", 10),
                "max_words": s.get("max_words", 14),
                "text": s.get("text", s.get("original_text", "")),
            }
            if s.get("guidance"):
                item["timing_guidance"] = s["guidance"]
            if s.get("translation_hint"):
                item["translation_hint"] = s["translation_hint"]
            items_for_prompt.append(item)

        batch_prompt = (
            "You are an expert audiovisual localization director translating video dialogue into natural spoken Telugu.\n"
            "Translate each dialogue segment into concise, natural conversational Telugu that strictly fits within its slot_seconds and target_words budget.\n\n"
            "Rules:\n"
            "1. Preserve conversational meaning, context across consecutive segments, and product/brand names (e.g. 'Gekko Dub', 'lip sync').\n"
            "2. Keep spoken Telugu natural and concise. Avoid explanations, repetitions, or optional commentary.\n"
            "3. Obey the target_words and max_words budget for each segment so speech duration matches the original timing.\n"
            "4. If a segment includes a translation_hint, apply that correction to its meaning.\n"
            "5. Return ONLY a valid JSON array of objects. Each object must have:\n"
            '   - "id": integer matching the input segment id\n'
            '   - "translated_text": string with the Telugu translation\n\n'
            f"Input dialogue segments:\n{json.dumps(items_for_prompt, ensure_ascii=False, indent=2)}\n\n"
            "Output ONLY the JSON array:"
        )

        try:
            raw_response = await self.translate(batch_prompt, target_language)
            parsed_translations = self._parse_batch_json(raw_response)
        except LLMIntegrationError:
            raise
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            logger.warning("Batch translation returned invalid structured output (%s); falling back to individual segments", exc)
            parsed_translations = {}

        # Validate that every input segment has a valid translation
        results: list[dict[str, Any]] = []
        for seg in segments:
            seg_id = seg["id"]
            if seg_id in parsed_translations and parsed_translations[seg_id].strip():
                trans_text = parsed_translations[seg_id].strip()
            else:
                # Fallback to single segment translation
                logger.info("Translating segment %s individually as fallback", seg_id)
                single_prompt = (
                    f"Translate the following dialogue into natural conversational {target_language}.\n"
                    f"Dialogue: {seg.get('text', seg.get('original_text', ''))}\n"
                    f"Available speech window: {seg.get('slot_duration', 5.0):.1f}s. "
                    f"Target ~{seg.get('target_words', 10)} words. Output ONLY the Telugu translation."
                )
                trans_text = await self.translate(single_prompt, target_language)

            results.append({
                "id": seg_id,
                "translated_text": trans_text,
            })

        return results

    @staticmethod
    def _parse_batch_json(text: str) -> dict[int, str]:
        cleaned = text.strip()
        if "```" in cleaned:
            # Extract content from code block
            match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
            if match:
                cleaned = match.group(1).strip()
        # Find start of JSON array
        array_start = cleaned.find("[")
        array_end = cleaned.rfind("]")
        if array_start != -1 and array_end != -1 and array_end > array_start:
            cleaned = cleaned[array_start:array_end + 1]

        data = json.loads(cleaned)
        if not isinstance(data, list):
            return {}
        results: dict[int, str] = {}
        for item in data:
            if isinstance(item, dict) and "id" in item and "translated_text" in item:
                try:
                    results[int(item["id"])] = str(item["translated_text"]).strip()
                except (ValueError, TypeError):
                    continue
        return results

    async def _translate_with_groq(self, dialogue: str, target_language: str) -> str:
        api_key = self.settings.groq_api_key
        model = self.settings.groq_model
        if not api_key:
            raise LLMIntegrationError("Groq API key is not configured.", status_code=503)
        if not model:
            raise LLMIntegrationError("Groq model is not configured.", status_code=503)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": translation_instruction(target_language)},
                {"role": "user", "content": dialogue},
            ],
        }
        async with self.client_factory(timeout=self.settings.llm_timeout_seconds) as client:
            response = await self._post(
                client,
                "https://api.groq.com/openai/v1/chat/completions",
                {"Authorization": f"Bearer {api_key}"},
                payload,
                "groq",
            )
        return self._extract_groq_translation(response)

    async def _translate_with_gemini(self, dialogue: str, target_language: str) -> str:
        api_key = self.settings.gemini_api_key
        model = self.settings.gemini_model
        if not api_key:
            raise LLMIntegrationError("Gemini API key is not configured.", status_code=503)
        if not model:
            raise LLMIntegrationError("Gemini model is not configured.", status_code=503)

        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                f"{translation_instruction(target_language)}"
                                f"\n\nDialogue:\n{dialogue}"
                            )
                        }
                    ]
                }
            ]
        }
        async with self.client_factory(timeout=self.settings.llm_timeout_seconds) as client:
            response = await self._post(
                client,
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"x-goog-api-key": api_key},
                payload,
                "gemini",
            )
        return self._extract_gemini_translation(response)

    async def _post(
        self,
        client: httpx.AsyncClient,
        url: str,
        auth_headers: dict[str, str],
        payload: dict[str, Any],
        provider: str,
    ) -> httpx.Response:
        try:
            response = await client.post(
                url,
                headers={"Content-Type": "application/json", **auth_headers},
                json=payload,
            )
            if response.status_code == 429:
                self._log_provider_error(provider, response)
                raise LLMIntegrationError("The LLM provider rate limit was exceeded.", 429)
            if response.is_error:
                self._log_provider_error(provider, response)
                raise LLMIntegrationError("The LLM provider returned an HTTP error.")
            return response
        except httpx.TimeoutException as exc:
            raise LLMIntegrationError("The LLM provider request timed out.", 504) from exc
        except httpx.RequestError as exc:
            raise LLMIntegrationError("The LLM provider request failed.", 502) from exc

    @staticmethod
    def _log_provider_error(provider: str, response: httpx.Response) -> None:
        error_code = "unknown"
        try:
            error = response.json().get("error", {})
            if isinstance(error, dict):
                code = error.get("code")
                if isinstance(code, (str, int)) and str(code):
                    error_code = str(code)
        except (ValueError, TypeError):
            error_code = "non_json"
        logger.warning(
            "LLM provider HTTP error: provider=%s status=%s error_code=%s",
            provider,
            response.status_code,
            re.sub(r"[^a-zA-Z0-9_.-]", "_", error_code)[:80],
        )

    @staticmethod
    def _extract_groq_translation(response: httpx.Response) -> str:
        try:
            msg = response.json()["choices"][0]["message"]
            value = msg.get("content")
            if not value and msg.get("reasoning"):
                value = msg.get("reasoning")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMIntegrationError("The Groq response was malformed.") from exc
        return LLMTranslationService._require_translation_text(value)

    @staticmethod
    def _extract_gemini_translation(response: httpx.Response) -> str:
        try:
            value = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMIntegrationError("The Gemini response was malformed.") from exc
        return LLMTranslationService._require_translation_text(value)

    @staticmethod
    def _require_translation_text(value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise LLMIntegrationError("The LLM response did not contain translation text.")
        cleaned = value.strip()
        cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()
        if cleaned.startswith("```") and cleaned.endswith("```"):
            lines = cleaned.splitlines()
            if len(lines) >= 2:
                cleaned = "\n".join(lines[1:-1]).strip()
        lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        telugu_lines = [l for l in lines if any("\u0C00" <= ch <= "\u0C7F" for ch in l)]
        if telugu_lines and len(lines) > 1 and len(cleaned) > 200:
            for tl in reversed(telugu_lines):
                tel_count = sum(1 for ch in tl if "\u0C00" <= ch <= "\u0C7F")
                if tel_count / max(1, len(tl)) > 0.30:
                    cleaned = tl
                    break
        if (cleaned.startswith('"') and cleaned.endswith('"')) or (cleaned.startswith("'") and cleaned.endswith("'")):
            cleaned = cleaned[1:-1].strip()
        return cleaned.strip()
