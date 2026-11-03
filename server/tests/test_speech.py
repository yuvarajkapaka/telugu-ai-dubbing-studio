import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app


class SpeechEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_synthesizes_one_segment_and_returns_wav(self):
        def synthesize(text, reference, transcript, output):
            Path(output).write_bytes(b"RIFFmock-wav")

        service = Mock()
        service.synthesize.side_effect = synthesize
        with patch("app.main.indicf5_service", service):
            response = self.client.post(
                "/api/speech/synthesize",
                data={
                    "text": "తెలుగు వాక్యం",
                    "reference_transcript": "Reference words",
                },
                files={"reference_audio": ("reference.wav", b"audio", "audio/wav")},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "audio/wav")
        service.synthesize.assert_called_once()
        output = Path(service.synthesize.call_args.args[3])
        self.assertFalse(output.exists())

    def test_missing_reference_audio_is_rejected(self):
        response = self.client.post(
            "/api/speech/synthesize",
            data={
                "text": "తెలుగు వాక్యం",
                "reference_transcript": "Reference words",
            },
        )

        self.assertEqual(response.status_code, 422)

    def test_unsupported_reference_audio_is_rejected(self):
        response = self.client.post(
            "/api/speech/synthesize",
            data={
                "text": "తెలుగు వాక్యం",
                "reference_transcript": "Reference words",
            },
            files={"reference_audio": ("reference.txt", b"text", "text/plain")},
        )

        self.assertEqual(response.status_code, 415)
