from collections.abc import Callable
import asyncio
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


def spoken_style_rules(target_language: str) -> str:
    """How the dub should sound. Shared by translation and shortening prompts."""
    if target_language.strip().lower() != "telugu":
        return f"Use concise, natural conversational {target_language}."
    return (
        "Write the way Telugu people actually speak today, not formal or textbook Telugu. "
        "Keep English words that Telugu speakers normally say in English: brand and product names, "
        "tech and business terms, and everyday borrowed words (for example video, upload, click, "
        "ads, app, coffee, subtitles, workflow, market, company, language). Do not replace them "
        "with rare pure-Telugu words.\n"
        "CRITICAL for the text-to-speech voice: write EVERYTHING in Telugu script. English words "
        "must be transliterated into Telugu letters by sound (Gekko Dub -> గెక్కో డబ్, upload -> "
        "అప్‌లోడ్, ads -> యాడ్స్, lip sync -> లిప్ సింక్). Never output Latin letters. Write numbers "
        "as spoken Telugu words (30 -> ముప్పై), never as digits."
    )


def batch_translation_instruction(target_language: str) -> str:
    return (
        f"You are an expert audiovisual localization director dubbing video dialogue "
        f"into spoken {target_language}.\n"
        "Rules:\n"
        "1. Preserve the full meaning and every key point, plus context across consecutive segments. "
        "Translate EVERY sentence in a segment, including short ones like \"Here's how.\" or "
        "\"Now watch the magic.\" Drop only filler words, never a sentence or a piece of information.\n"
        f"2. {spoken_style_rules(target_language)}\n"
        "3. Each segment's speech must fit its slot_seconds: aim for target_words and never exceed max_words.\n"
        "4. Apply any translation_hint given for a segment.\n"
        "5. No explanations, notes, or alternatives.\n"
        'Respond with a JSON object: {"translations": [{"id": <input id>, "translated_text": "<text>"}]} '
        "containing exactly one entry for every input id."
    )


def batch_shorten_instruction(target_language: str) -> str:
    return (
        f"You are a dubbing script editor. Each item holds {target_language} dialogue that is too long "
        "for its time slot. Rewrite each one more concisely so it fits within max_words, keeping the "
        "essential meaning, names, speaker intent, and complete grammar. Drop optional detail, "
        "repetition, and filler.\n"
        f"{spoken_style_rules(target_language)}\n"
        'Respond with a JSON object: {"translations": [{"id": <input id>, "translated_text": "<text>"}]} '
        "containing exactly one entry for every input id."
    )


def batch_script_fix_instruction() -> str:
    return (
        "Each item is spoken Telugu dialogue for a Telugu text-to-speech voice that can only read "
        "Telugu script. Rewrite it so it contains no Latin letters and no digits: transliterate "
        "every English word into Telugu letters by its English pronunciation, and write numbers as "
        "spoken Telugu words. Change nothing else.\n"
        'Respond with a JSON object: {"translations": [{"id": <input id>, "translated_text": "<text>"}]} '
        "containing exactly one entry for every input id."
    )


def review_instruction() -> str:
    return (
        "You are a meticulous Telugu proofreader for a dubbing script. You get the English source "
        "lines and draft spoken-Telugu translations.\n"
        "Step 1 - names: find every brand, product, person and place name in the source. Speech "
        "recognition may spell one name several ways (e.g. 'Gekko Dub', 'GeckoDubb', 'Geckodub' are "
        "the same brand): merge them. Decide how the name is actually PRONOUNCED in English (write a "
        "simple respelling like 'GEK-oh dub'; note hard vs soft g/c), then give ONE Telugu-script "
        "spelling that matches that pronunciation (Gekko -> గెక్కో with a hard g, never జెక్కో).\n"
        "Step 2 - fix each draft: correct Telugu spelling mistakes (wrong or missing vowel signs, "
        "e.g. స్వదష్టమైన -> స్వాదిష్టమైన), and write every name exactly as its Step-1 spelling. "
        "Do NOT rephrase, shorten, add or translate anything else; keep English loanwords in Telugu "
        "script as they are; never use Latin letters or digits.\n"
        'Respond with JSON: {"glossary": [{"variants": ["..."], "pronunciation": "...", '
        '"telugu": "..."}], "translations": [{"id": <id>, "translated_text": "<fixed text>"}]} '
        "with one translation for every input id."
    )


def apply_glossary(text: str, glossary: list[dict[str, Any]]) -> str:
    """Force canonical Telugu spellings of names, fixing near-miss variants like జెక్కో -> గెక్కో.

    Matches the canonical spelling against each word window (ignoring attached suffixes such as
    -తో) and replaces close but different spellings, keeping the suffix.
    """
    import difflib

    words = text.split(" ")
    for term in glossary:
        canonical = str(term.get("telugu", "")).strip()
        if len(canonical) < 3 or canonical in text:
            continue
        size = len(canonical.split(" "))
        best: tuple[float, int] | None = None
        for start in range(0, max(0, len(words) - size + 1)):
            window = " ".join(words[start:start + size])
            head = window[: len(canonical)]
            score = difflib.SequenceMatcher(None, canonical, head).ratio()
            if score >= 0.8 and (best is None or score > best[0]):
                best = (score, start)
        if best is not None:
            start = best[1]
            window = " ".join(words[start:start + size])
            replaced = canonical + window[len(canonical):]
            words[start:start + size] = replaced.split(" ")
            text = " ".join(words)
    return text


_NON_TELUGU_SCRIPT = re.compile(r"[A-Za-z0-9]")


def needs_script_fix(text: str) -> bool:
    """True when Telugu TTS input still contains Latin letters or digits."""
    return bool(_NON_TELUGU_SCRIPT.search(text or ""))


class LLMIntegrationError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class LLMTranslationService:
    def __init__(
        self,
        settings: Settings,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
        sleep: Callable[[float], Any] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self.client_factory = client_factory
        self._sleep = sleep
        # Canonical Telugu spellings of names for this job, filled by review_dialogue().
        self.glossary: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ public

    async def translate(self, dialogue: str, target_language: str = "Telugu") -> str:
        """Free-text translation (or rewrite) of a single piece of dialogue."""
        raw = await self.complete(translation_instruction(target_language), dialogue)
        return self._require_translation_text(raw)

    async def complete(
        self, system: str, user: str, json_mode: bool = False, temperature: float | None = None
    ) -> str:
        provider = self.settings.llm_provider.strip().lower()
        temp = self.settings.llm_temperature if temperature is None else temperature
        if provider == "groq":
            return await self._complete_with_groq(system, user, json_mode, temp)
        if provider == "gemini":
            return await self._complete_with_gemini(system, user, json_mode, temp)
        raise LLMIntegrationError("Unsupported LLM provider.", status_code=400)

    async def translate_dialogue(
        self,
        segments: list[dict[str, Any]],
        target_language: str = "Telugu",
    ) -> list[dict[str, Any]]:
        """Translate, then proofread: consistent name spellings and no spelling slips."""
        drafts = await self.translate_batch(segments, target_language)
        if target_language.strip().lower() != "telugu":
            return drafts
        sources = {s["id"]: s.get("text", s.get("original_text", "")) for s in segments}
        reviewed = await self.review_dialogue(sources, {d["id"]: d["translated_text"] for d in drafts})
        return [{"id": d["id"], "translated_text": reviewed.get(d["id"], d["translated_text"])} for d in drafts]

    async def review_dialogue(self, sources: dict[int, str], drafts: dict[int, str]) -> dict[int, str]:
        """Proofread Telugu drafts; sets self.glossary. Falls back to the drafts on any failure."""
        payload = [{"id": key, "source": sources.get(key, ""), "draft": value} for key, value in drafts.items()]
        try:
            raw = await self.complete(
                review_instruction(),
                json.dumps({"segments": payload}, ensure_ascii=False),
                json_mode=True,
                temperature=0.0,
            )
            data = json.loads(self._strip_json_wrappers(raw))
        except LLMIntegrationError as exc:
            logger.warning("Translation review skipped: %s", exc)
            return dict(drafts)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            logger.warning("Translation review returned invalid JSON (%s); keeping drafts", exc)
            return dict(drafts)

        glossary = data.get("glossary") if isinstance(data, dict) else None
        self.glossary = [
            term for term in (glossary or [])
            if isinstance(term, dict) and isinstance(term.get("telugu"), str) and term["telugu"].strip()
            and not needs_script_fix(term["telugu"])
        ]
        fixed = self._parse_batch_json(json.dumps(data, ensure_ascii=False))
        result: dict[int, str] = {}
        for key, draft in drafts.items():
            candidate = fixed.get(key, "").strip()
            # Reject a "fix" that lost or invented a lot of text; the reviewer must only correct.
            if not candidate or abs(len(candidate) - len(draft)) > max(12, 0.25 * len(draft)):
                candidate = draft
            result[key] = self.enforce_glossary(candidate)
        return result

    def enforce_glossary(self, text: str) -> str:
        return apply_glossary(text, self.glossary) if self.glossary else text

    @staticmethod
    def _strip_json_wrappers(text: str) -> str:
        cleaned = re.sub(r"<think>.*?</think>", "", text.strip(), flags=re.DOTALL).strip()
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
        if match:
            cleaned = match.group(1).strip()
        start, end = cleaned.find("{"), cleaned.rfind("}")
        return cleaned[start:end + 1] if start != -1 and end > start else cleaned

    async def translate_batch(
        self,
        segments: list[dict[str, Any]],
        target_language: str = "Telugu",
    ) -> list[dict[str, Any]]:
        """Translate all segments in one context-aware structured request."""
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

        parsed = await self._structured_call(
            batch_translation_instruction(target_language),
            json.dumps({"segments": items_for_prompt}, ensure_ascii=False),
        )

        results: list[dict[str, Any]] = []
        for seg in segments:
            seg_id = seg["id"]
            text = parsed.get(seg_id, "").strip()
            if not text:
                logger.info("Translating segment %s individually as fallback", seg_id)
                single_prompt = (
                    f"Translate into natural conversational {target_language}.\n"
                    f"Dialogue: {seg.get('text', seg.get('original_text', ''))}\n"
                    f"Available speech window: {float(seg.get('slot_duration', 5.0)):.1f}s. "
                    f"Target ~{seg.get('target_words', 10)} words. Output ONLY the translation."
                )
                text = await self.translate(single_prompt, target_language)
            results.append({"id": seg_id, "translated_text": text})
        return results

    async def shorten_batch(
        self,
        items: list[dict[str, Any]],
        target_language: str = "Telugu",
    ) -> dict[int, str]:
        """Ask for shorter versions of several over-long translations in one call.

        Each item needs id, original_text, translated_text, slot_seconds, max_words.
        Returns only the ids the model answered; callers keep the old text otherwise.
        """
        if not items:
            return {}
        payload = [
            {
                "id": item["id"],
                "source_text": item.get("original_text", ""),
                "current_text": item["translated_text"],
                "slot_seconds": round(float(item["slot_seconds"]), 2),
                "max_words": item["max_words"],
            }
            for item in items
        ]
        request: dict[str, Any] = {"segments": payload}
        if self.glossary:
            request["name_spellings"] = [
                {"name": (t.get("variants") or [""])[0], "telugu": t["telugu"]} for t in self.glossary
            ]
        parsed = await self._structured_call(
            batch_shorten_instruction(target_language)
            + ("\nWrite every name exactly as given in name_spellings." if self.glossary else ""),
            json.dumps(request, ensure_ascii=False),
        )
        return {key: self.enforce_glossary(value) for key, value in parsed.items() if value.strip()}

    async def fix_script_batch(self, items: dict[int, str]) -> dict[int, str]:
        """Transliterate leftover Latin words and digits into Telugu script.

        Returns updated text for the ids that came back clean; others are omitted.
        """
        if not items:
            return {}
        payload = [{"id": key, "text": value} for key, value in items.items()]
        parsed = await self._structured_call(
            batch_script_fix_instruction(),
            json.dumps({"segments": payload}, ensure_ascii=False),
        )
        return {key: value for key, value in parsed.items() if value.strip()}

    # ---------------------------------------------------------------- helpers

    async def _structured_call(self, system: str, user: str) -> dict[int, str]:
        try:
            raw = await self.complete(system, user, json_mode=True)
            return self._parse_batch_json(raw)
        except LLMIntegrationError:
            raise
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            logger.warning("LLM returned invalid structured output (%s)", exc)
            return {}

    @staticmethod
    def _parse_batch_json(text: str) -> dict[int, str]:
        cleaned = re.sub(r"<think>.*?</think>", "", text.strip(), flags=re.DOTALL).strip()
        if "```" in cleaned:
            match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
            if match:
                cleaned = match.group(1).strip()
        try:
            data: Any = json.loads(cleaned)
        except json.JSONDecodeError:
            # Salvage the outermost array or object from surrounding chatter.
            for open_ch, close_ch in (("{", "}"), ("[", "]")):
                start, end = cleaned.find(open_ch), cleaned.rfind(close_ch)
                if start != -1 and end > start:
                    try:
                        data = json.loads(cleaned[start:end + 1])
                        break
                    except json.JSONDecodeError:
                        continue
            else:
                raise

        if isinstance(data, dict):
            data = next(
                (value for key in ("translations", "segments", "items", "results") if isinstance(value := data.get(key), list)),
                next((value for value in data.values() if isinstance(value, list)), []),
            )
        if not isinstance(data, list):
            return {}

        results: dict[int, str] = {}
        for item in data:
            if not isinstance(item, dict) or "id" not in item:
                continue
            value = next(
                (item[key] for key in ("translated_text", "translation", "text", "telugu") if isinstance(item.get(key), str)),
                None,
            )
            if value is None:
                continue
            try:
                results[int(item["id"])] = value.strip()
            except (ValueError, TypeError):
                continue
        return results

    async def _complete_with_groq(self, system: str, user: str, json_mode: bool, temperature: float) -> str:
        api_key = self.settings.groq_api_key
        model = self.settings.groq_model
        if not api_key:
            raise LLMIntegrationError("Groq API key is not configured.", status_code=503)
        if not model:
            raise LLMIntegrationError("Groq model is not configured.", status_code=503)

        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        }
        if self.settings.groq_reasoning_effort:
            payload["reasoning_effort"] = self.settings.groq_reasoning_effort
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        response = await self._post(
            "https://api.groq.com/openai/v1/chat/completions",
            {"Authorization": f"Bearer {api_key}"},
            payload,
            "groq",
        )
        return self._extract_groq_text(response)

    async def _complete_with_gemini(self, system: str, user: str, json_mode: bool, temperature: float) -> str:
        api_key = self.settings.gemini_api_key
        model = self.settings.gemini_model
        if not api_key:
            raise LLMIntegrationError("Gemini API key is not configured.", status_code=503)
        if not model:
            raise LLMIntegrationError("Gemini model is not configured.", status_code=503)

        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"
        payload = {
            "contents": [{"parts": [{"text": f"{system}\n\nDialogue:\n{user}"}]}],
            "generationConfig": generation_config,
        }
        response = await self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"x-goog-api-key": api_key},
            payload,
            "gemini",
        )
        return self._extract_gemini_text(response)

    async def _post(
        self,
        url: str,
        auth_headers: dict[str, str],
        payload: dict[str, Any],
        provider: str,
    ) -> httpx.Response:
        attempts = max(1, self.settings.llm_max_retries + 1)
        async with self.client_factory(timeout=self.settings.llm_timeout_seconds) as client:
            for attempt in range(attempts):
                last_attempt = attempt == attempts - 1
                try:
                    response = await client.post(
                        url,
                        headers={"Content-Type": "application/json", **auth_headers},
                        json=payload,
                    )
                except httpx.TimeoutException as exc:
                    if last_attempt:
                        raise LLMIntegrationError("The LLM provider request timed out.", 504) from exc
                    await self._sleep(self._backoff(attempt))
                    continue
                except httpx.RequestError as exc:
                    if last_attempt:
                        raise LLMIntegrationError("The LLM provider request failed.", 502) from exc
                    await self._sleep(self._backoff(attempt))
                    continue

                if response.status_code in _RETRYABLE_STATUS and not last_attempt:
                    self._log_provider_error(provider, response)
                    await self._sleep(self._retry_delay(response, attempt))
                    continue
                if response.status_code == 429:
                    self._log_provider_error(provider, response)
                    raise LLMIntegrationError("The LLM provider rate limit was exceeded.", 429)
                if response.is_error:
                    self._log_provider_error(provider, response)
                    raise LLMIntegrationError("The LLM provider returned an HTTP error.")
                return response
        raise LLMIntegrationError("The LLM provider request failed.", 502)

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(20.0, 1.0 * (2 ** attempt))

    def _retry_delay(self, response: httpx.Response, attempt: int) -> float:
        header = response.headers.get("retry-after")
        if header:
            try:
                return max(0.0, min(30.0, float(header)))
            except ValueError:
                pass
        return self._backoff(attempt)

    @staticmethod
    def _log_provider_error(provider: str, response: httpx.Response) -> None:
        error_code = "unknown"
        try:
            error = response.json().get("error", {})
            if isinstance(error, dict):
                code = error.get("code")
                if isinstance(code, (str, int)) and str(code):
                    error_code = str(code)
        except (ValueError, TypeError, AttributeError):
            error_code = "non_json"
        logger.warning(
            "LLM provider HTTP error: provider=%s status=%s error_code=%s",
            provider,
            response.status_code,
            re.sub(r"[^a-zA-Z0-9_.-]", "_", error_code)[:80],
        )

    @staticmethod
    def _extract_groq_text(response: httpx.Response) -> str:
        try:
            value = response.json()["choices"][0]["message"].get("content")
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise LLMIntegrationError("The Groq response was malformed.") from exc
        # Never fall back to the model's `reasoning` field: that is chain-of-thought,
        # not dialogue, and would be spoken aloud by TTS.
        if not isinstance(value, str) or not value.strip():
            raise LLMIntegrationError("The LLM response did not contain translation text.")
        return value

    @staticmethod
    def _extract_gemini_text(response: httpx.Response) -> str:
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            value = "".join(part.get("text", "") for part in parts if not part.get("thought"))
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise LLMIntegrationError("The Gemini response was malformed.") from exc
        if not value.strip():
            raise LLMIntegrationError("The LLM response did not contain translation text.")
        return value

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
        telugu_lines = [l for l in lines if any("ఀ" <= ch <= "౿" for ch in l)]
        if telugu_lines and len(lines) > 1 and len(cleaned) > 200:
            for tl in reversed(telugu_lines):
                tel_count = sum(1 for ch in tl if "ఀ" <= ch <= "౿")
                if tel_count / max(1, len(tl)) > 0.30:
                    cleaned = tl
                    break
        if (cleaned.startswith('"') and cleaned.endswith('"')) or (cleaned.startswith("'") and cleaned.endswith("'")):
            cleaned = cleaned[1:-1].strip()
        if not cleaned:
            raise LLMIntegrationError("The LLM response did not contain translation text.")
        return cleaned.strip()
