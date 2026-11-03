import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.transcription_service import (
    TranscriptionError,
    TranscriptionResult,
    TranscriptionSegmentResult,
)


class TranscriptionEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.result = TranscriptionResult(
            language="en",
            language_probability=0.9978,
            segments=[
                TranscriptionSegmentResult(
                    start=0.0,
                    end=4.0,
                    text="The stale smell of old beer lingers.",
                )
            ],
        )

    def test_successful_transcription_returns_structured_response(self):
        service = Mock()
        service.transcribe.return_value = self.result
        with patch("app.main.transcription_service", service):
            response = self.client.post(
                "/api/transcription/transcribe",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "language": "en",
            "language_probability": 0.9978,
            "segments": [
                {
                    "start": 0.0,
                    "end": 4.0,
                    "text": "The stale smell of old beer lingers.",
                }
            ],
        })
        service.transcribe.assert_called_once()

    def test_empty_upload_is_rejected(self):
        response = self.client.post(
            "/api/transcription/transcribe",
            files={"file": ("sample.wav", b"", "audio/wav")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("empty", response.json()["detail"])

    def test_unsupported_format_is_rejected(self):
        response = self.client.post(
            "/api/transcription/transcribe",
            files={"file": ("sample.txt", b"not audio", "text/plain")},
        )

        self.assertEqual(response.status_code, 415)

    def test_service_error_is_sanitized(self):
        service = Mock()
        service.transcribe.side_effect = TranscriptionError("Audio transcription failed.")
        with patch("app.main.transcription_service", service):
            response = self.client.post(
                "/api/transcription/transcribe",
                files={"file": ("sample.wav", b"audio bytes", "audio/wav")},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Audio transcription failed.")

    def test_temporary_file_is_removed_after_transcription(self):
        captured_path: list[Path] = []

        def transcribe(path: Path) -> TranscriptionResult:
            captured_path.append(path)
            self.assertTrue(path.is_file())
            return self.result

        service = Mock()
        service.transcribe.side_effect = transcribe
        with patch("app.main.transcription_service", service):
            response = self.client.post(
                "/api/transcription/transcribe",
                files={"file": ("sample.flac", b"audio bytes", "audio/flac")},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(captured_path), 1)
        self.assertFalse(captured_path[0].exists())
