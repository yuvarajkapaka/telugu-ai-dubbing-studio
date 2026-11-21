import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.transcription_service import (
    TranscriptionError,
    TranscriptionResult,
    TranscriptionSegmentResult,
)
from app.llm_service import LLMIntegrationError


class DubbingEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.transcription = TranscriptionResult(
            language="en",
            language_probability=0.99,
            segments=[
                TranscriptionSegmentResult(0.0, 2.0, "Hello."),
                TranscriptionSegmentResult(2.0, 4.5, "How are you?"),
            ],
        )

    def _services(self):
        transcription_service = Mock()
        transcription_service.transcribe.return_value = self.transcription
        translation_service = Mock()
        translation_service.translate_batch = AsyncMock(
            return_value=[
                {"id": 0, "translated_text": "నమస్కారం."},
                {"id": 1, "translated_text": "ఎలా ఉన్నావు?"},
            ]
        )
        return transcription_service, translation_service

    def test_successful_translation_preserves_timestamps_and_text(self):
        transcription_service, translation_service = self._services()
        with (
            patch("app.main.transcription_service", transcription_service),
            patch(
                "app.main.LLMTranslationService",
                return_value=translation_service,
            ),
        ):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
                data={"target_language": "Telugu"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "source_language": "en",
                "target_language": "Telugu",
                "segments": [
                    {
                        "start": 0.0,
                        "end": 2.0,
                        "original_text": "Hello.",
                        "translated_text": "నమస్కారం.",
                    },
                    {
                        "start": 2.0,
                        "end": 4.5,
                        "original_text": "How are you?",
                        "translated_text": "ఎలా ఉన్నావు?",
                    },
                ],
            },
        )
        # The whole transcript goes to the LLM in one context-aware batch.
        translation_service.translate_batch.assert_awaited_once()
        inputs, language = translation_service.translate_batch.await_args.args
        self.assertEqual(language, "Telugu")
        self.assertEqual([item["text"] for item in inputs], ["Hello.", "How are you?"])

    def test_target_language_defaults_to_telugu(self):
        transcription_service, translation_service = self._services()
        with (
            patch("app.main.transcription_service", transcription_service),
            patch(
                "app.main.LLMTranslationService",
                return_value=translation_service,
            ),
        ):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["target_language"], "Telugu")

    def test_empty_transcript_is_rejected(self):
        transcription_service = Mock()
        transcription_service.transcribe.return_value = TranscriptionResult(
            language="en",
            language_probability=0.5,
            segments=[],
        )
        with patch("app.main.transcription_service", transcription_service):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("No dialogue", response.json()["detail"])

    def test_transcription_failure_is_reported(self):
        transcription_service = Mock()
        transcription_service.transcribe.side_effect = TranscriptionError(
            "Audio transcription failed."
        )
        with patch("app.main.transcription_service", transcription_service):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Audio transcription failed.")

    def test_translation_failure_is_sanitized(self):
        transcription_service = Mock()
        transcription_service.transcribe.return_value = self.transcription
        translation_service = Mock()
        translation_service.translate_batch = AsyncMock(
            side_effect=LLMIntegrationError("provider secret details", 502)
        )
        with (
            patch("app.main.transcription_service", transcription_service),
            patch(
                "app.main.LLMTranslationService",
                return_value=translation_service,
            ),
        ):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            response.json()["detail"],
            "Translation of the transcript failed.",
        )

    def test_invalid_input_is_rejected(self):
        missing_file = self.client.post(
            "/api/dubbing/translate-transcript",
            data={"target_language": "Telugu"},
        )
        unsupported_file = self.client.post(
            "/api/dubbing/translate-transcript",
            files={"file": ("sample.txt", b"text", "text/plain")},
        )
        empty_language = self.client.post(
            "/api/dubbing/translate-transcript",
            files={"file": ("sample.wav", b"audio", "audio/wav")},
            data={"target_language": "   "},
        )

        self.assertEqual(missing_file.status_code, 422)
        self.assertEqual(unsupported_file.status_code, 415)
        self.assertEqual(empty_language.status_code, 422)

    def test_temporary_file_is_removed_after_success(self):
        captured_path: list[Path] = []

        def transcribe(path: Path) -> TranscriptionResult:
            captured_path.append(path)
            self.assertTrue(path.is_file())
            return self.transcription

        transcription_service = Mock()
        transcription_service.transcribe.side_effect = transcribe
        translation_service = Mock()
        translation_service.translate_batch = AsyncMock(
            return_value=[{"id": 0, "translated_text": "తెలుగు"}, {"id": 1, "translated_text": "తెలుగు"}]
        )
        with (
            patch("app.main.transcription_service", transcription_service),
            patch(
                "app.main.LLMTranslationService",
                return_value=translation_service,
            ),
        ):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.flac", b"audio bytes", "audio/flac")},
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(captured_path[0].exists())

    def test_temporary_file_is_removed_after_translation_failure(self):
        captured_path: list[Path] = []

        def transcribe(path: Path) -> TranscriptionResult:
            captured_path.append(path)
            self.assertTrue(path.is_file())
            return self.transcription

        transcription_service = Mock()
        transcription_service.transcribe.side_effect = transcribe
        translation_service = Mock()
        translation_service.translate_batch = AsyncMock(
            side_effect=LLMIntegrationError("provider failure", 502)
        )
        with (
            patch("app.main.transcription_service", transcription_service),
            patch(
                "app.main.LLMTranslationService",
                return_value=translation_service,
            ),
        ):
            response = self.client.post(
                "/api/dubbing/translate-transcript",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 502)
        self.assertFalse(captured_path[0].exists())
