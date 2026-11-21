import asyncio
import json
import unittest

import httpx
from unittest.mock import AsyncMock

from app.config import Settings
from app.llm_service import LLMIntegrationError, LLMTranslationService


async def _no_sleep(_seconds):
    return None


class LLMTranslationServiceTests(unittest.TestCase):
    def run_async(self, coroutine):
        return asyncio.run(coroutine)

    def test_groq_translation_uses_chat_completions_format(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/openai/v1/chat/completions")
            self.assertEqual(request.headers["authorization"], "Bearer groq-secret")
            self.assertEqual(json.loads(request.content)["model"], "available-groq-model")
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "నమస్కారం"}}]},
            )

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        result = self.run_async(LLMTranslationService(settings, factory).translate("Hello"))

        self.assertEqual(result, "నమస్కారం")

    def test_gemini_translation_uses_generate_content_format(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/v1beta/models/available-gemini-model:generateContent")
            self.assertEqual(request.headers["x-goog-api-key"], "gemini-secret")
            body = json.loads(request.content)
            self.assertIn(
                "Translate the following dialogue into Telugu",
                body["contents"][0]["parts"][0]["text"],
            )
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "నమస్కారం"}]}}]},
            )

        settings = Settings(
            llm_provider="gemini",
            gemini_api_key="gemini-secret",
            gemini_model="available-gemini-model",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        result = self.run_async(LLMTranslationService(settings, factory).translate("Hello"))

        self.assertEqual(result, "నమస్కారం")

    def test_missing_key_is_reported_without_a_provider_request(self):
        settings = Settings(
            _env_file=None,
            llm_provider="groq",
            groq_model="available-groq-model",
        )
        service = LLMTranslationService(settings)

        with self.assertRaisesRegex(LLMIntegrationError, "API key is not configured"):
            self.run_async(service.translate("Hello"))

    def test_rate_limit_is_sanitized(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, json={"error": {"message": "secret provider detail"}})

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        with self.assertRaisesRegex(LLMIntegrationError, "rate limit was exceeded"):
            self.run_async(LLMTranslationService(settings, factory, sleep=_no_sleep).translate("Hello"))

    def test_transient_errors_are_retried_honouring_retry_after(self):
        calls = []
        delays = []

        async def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            if len(calls) == 1:
                return httpx.Response(429, headers={"retry-after": "2"}, json={"error": {}})
            if len(calls) == 2:
                return httpx.Response(503, json={"error": {}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "నమస్కారం"}}]})

        async def record_sleep(seconds):
            delays.append(seconds)

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
            llm_max_retries=3,
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        result = self.run_async(
            LLMTranslationService(settings, factory, sleep=record_sleep).translate("Hello")
        )

        self.assertEqual(result, "నమస్కారం")
        self.assertEqual(len(calls), 3)
        self.assertEqual(delays[0], 2.0)

    def test_reasoning_field_is_never_used_as_translation(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "", "reasoning": "The user wants..."}}]},
            )

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        with self.assertRaisesRegex(LLMIntegrationError, "did not contain translation text"):
            self.run_async(LLMTranslationService(settings, factory).translate("Hello"))

    def test_batch_uses_json_mode_and_reasoning_effort(self):
        bodies = []

        async def handler(request: httpx.Request) -> httpx.Response:
            bodies.append(json.loads(request.content))
            content = json.dumps({"translations": [{"id": 0, "translated_text": "నమస్కారం"}]})
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
            groq_reasoning_effort="none",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        result = self.run_async(
            LLMTranslationService(settings, factory).translate_batch([{"id": 0, "text": "Hello"}])
        )

        self.assertEqual(result, [{"id": 0, "translated_text": "నమస్కారం"}])
        self.assertEqual(bodies[0]["response_format"], {"type": "json_object"})
        self.assertEqual(bodies[0]["reasoning_effort"], "none")
        self.assertIn("translations", bodies[0]["messages"][0]["content"])

    def test_batch_parser_accepts_object_wrappers_and_alternate_keys(self):
        parse = LLMTranslationService._parse_batch_json
        self.assertEqual(
            parse('{"translations": [{"id": 0, "text": "ఒకటి"}, {"id": "1", "translation": "రెండు"}]}'),
            {0: "ఒకటి", 1: "రెండు"},
        )
        self.assertEqual(
            parse('Sure!\n```json\n[{"id": 2, "translated_text": "మూడు"}]\n```'),
            {2: "మూడు"},
        )

    def test_provider_http_error_logs_status_without_request_data(self):
        dialogue = "private dialogue that must not be logged"

        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": f"invalid request for {dialogue}",
                        "code": "invalid_request",
                    }
                },
            )

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        with self.assertLogs("app.llm_service", level="WARNING") as logs:
            with self.assertRaisesRegex(LLMIntegrationError, "HTTP error"):
                self.run_async(LLMTranslationService(settings, factory).translate(dialogue))

        output = "\n".join(logs.output)
        self.assertIn("status=400", output)
        self.assertNotIn(dialogue, output)
        self.assertNotIn("groq-secret", output)

    def test_malformed_response_is_rejected(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"choices": []})

        settings = Settings(
            llm_provider="groq",
            groq_api_key="groq-secret",
            groq_model="available-groq-model",
        )
        transport = httpx.MockTransport(handler)
        factory = lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)

        with self.assertRaisesRegex(LLMIntegrationError, "response was malformed"):
            self.run_async(LLMTranslationService(settings, factory).translate("Hello"))


class TeluguScriptTests(unittest.TestCase):
    def test_needs_script_fix_flags_latin_and_digits(self):
        from app.llm_service import needs_script_fix

        self.assertTrue(needs_script_fix("Gekko Dub తో అప్‌లోడ్ చేయండి"))
        self.assertTrue(needs_script_fix("ఈ 30 సెకన్ల వర్క్‌ఫ్లో"))
        self.assertFalse(needs_script_fix("గెక్కో డబ్‌తో వీడియోలు అప్‌లోడ్ చేయండి."))

    def test_telugu_prompts_require_telugu_script_and_keep_english_words(self):
        from app.llm_service import batch_shorten_instruction, batch_translation_instruction

        for prompt in (batch_translation_instruction("Telugu"), batch_shorten_instruction("Telugu")):
            self.assertIn("Telugu script", prompt)
            self.assertIn("transliterated", prompt)


class TranslationReviewTests(unittest.TestCase):
    GLOSSARY = [{"variants": ["Gekko Dub", "GeckoDubb"], "pronunciation": "GEK-oh dub", "telugu": "గెక్కో డబ్"}]

    def test_glossary_fixes_near_miss_spelling_and_keeps_suffix(self):
        from app.llm_service import apply_glossary

        self.assertEqual(
            apply_glossary("ఈరోజే జెక్కో డబ్‌తో మీ యాడ్స్‌ను స్కేల్ చేయండి.", self.GLOSSARY),
            "ఈరోజే గెక్కో డబ్‌తో మీ యాడ్స్‌ను స్కేల్ చేయండి.",
        )

    def test_glossary_leaves_unrelated_text_alone(self):
        from app.llm_service import apply_glossary

        text = "రుచికరమైన కాఫీతో రోజు మొదలుపెట్టడం అద్భుతం."
        self.assertEqual(apply_glossary(text, self.GLOSSARY), text)

    def test_review_applies_fixes_and_glossary(self):
        reply = json.dumps({
            "glossary": self.GLOSSARY,
            "translations": [
                {"id": 0, "translated_text": "స్వాదిష్టమైన కాఫీ."},
                {"id": 1, "translated_text": "జెక్కో డబ్‌తో స్కేల్ చేయండి."},
            ],
        }, ensure_ascii=False)
        service = LLMTranslationService(Settings(llm_provider="groq", groq_api_key="k", groq_model="m"))
        service.complete = AsyncMock(return_value=reply)
        result = asyncio.run(service.review_dialogue(
            {0: "Delicious coffee.", 1: "Scale with Gekko Dub."},
            {0: "స్వదష్టమైన కాఫీ.", 1: "జెక్కో డబ్‌తో స్కేల్ చేయండి."},
        ))
        self.assertEqual(result[0], "స్వాదిష్టమైన కాఫీ.")
        self.assertEqual(result[1], "గెక్కో డబ్‌తో స్కేల్ చేయండి.")
        self.assertEqual(service.glossary[0]["telugu"], "గెక్కో డబ్")

    def test_review_rejects_rewrites_and_survives_bad_output(self):
        service = LLMTranslationService(Settings(llm_provider="groq", groq_api_key="k", groq_model="m"))
        draft = {0: "రుచికరమైన కాఫీతో రోజు మొదలుపెట్టడం అద్భుతం."}
        service.complete = AsyncMock(return_value=json.dumps(
            {"glossary": [], "translations": [{"id": 0, "translated_text": "కాఫీ."}]}, ensure_ascii=False))
        self.assertEqual(asyncio.run(service.review_dialogue({0: "x"}, draft)), draft)
        service.complete = AsyncMock(return_value="not json")
        self.assertEqual(asyncio.run(service.review_dialogue({0: "x"}, draft)), draft)
