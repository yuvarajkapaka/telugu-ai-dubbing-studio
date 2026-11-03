import asyncio
import json
import unittest

import httpx

from app.config import Settings
from app.llm_service import LLMIntegrationError, LLMTranslationService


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
            self.run_async(LLMTranslationService(settings, factory).translate("Hello"))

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
