import tempfile
import unittest
import wave
import sys
import types
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from app.config import Settings
from app.indicf5_service import IndicF5Error, IndicF5TTSService


class IndicF5ServiceTests(unittest.TestCase):
    def _wav(self, directory: str) -> Path:
        path = Path(directory) / "reference.wav"
        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(24_000)
            wav_file.writeframes(b"\x00\x00" * 24_000)
        return path

    def test_model_loading_is_lazy_and_cached(self):
        service = IndicF5TTSService(Settings())
        model = Mock(return_value=np.array([0.0, 0.5, -0.5], dtype=np.float32))
        output = Path(tempfile.gettempdir()) / "indicf5-test.wav"
        with tempfile.TemporaryDirectory() as directory:
            reference = self._wav(directory)
            auto_model = Mock(from_pretrained=Mock(return_value=model))
            fake_transformers = types.SimpleNamespace(AutoModel=auto_model)
            fake_soundfile = types.SimpleNamespace(write=Mock())
            with (
                patch.dict(
                    sys.modules,
                    {"transformers": fake_transformers, "soundfile": fake_soundfile},
                ),
            ):
                service.synthesize("తెలుగు వాక్యం", reference, "తెలుగు", output)
                service.synthesize("మరొక వాక్యం", reference, "తెలుగు", output)

        self.assertEqual(auto_model.from_pretrained.call_count, 1)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(fake_soundfile.write.call_count, 2)
        output.unlink(missing_ok=True)

    def test_missing_transcript_is_rejected(self):
        service = IndicF5TTSService(Settings())
        with self.assertRaisesRegex(IndicF5Error, "transcript"):
            service._validate_inputs("తెలుగు", Path("reference.wav"), "")

    def test_audio_is_normalized_without_clipping(self):
        values = IndicF5TTSService._normalize_audio(np.array([0, 2, -4], dtype=np.float32))
        np.testing.assert_allclose(values, [0.0, 0.5, -1.0])

    def test_missing_transformers_is_reported(self):
        service = IndicF5TTSService(Settings())
        service.settings.indicf5_python_executable = Path("missing-python.exe")
        with patch.dict("sys.modules", {"transformers": None}):
            with self.assertRaisesRegex(IndicF5Error, "dependencies"):
                service._get_model()

    def test_worker_timeout_is_reported_and_worker_is_stopped(self):
        service = IndicF5TTSService(Settings(indicf5_worker_timeout_seconds=0.01))
        worker = Mock()
        worker.poll.return_value = None
        worker.stdin.write = Mock()
        worker.stdin.flush = Mock()
        worker.stdout.readline = Mock(
            side_effect=lambda: __import__("time").sleep(1)
        )
        service._worker = worker
        with self.assertRaisesRegex(IndicF5Error, "timed out"):
            service._run_worker(
                "తెలుగు",
                Path("reference.wav"),
                "reference",
                Path("output.wav"),
            )
        worker.kill.assert_called_once()
        worker.wait.assert_called_once_with(timeout=10)
        self.assertIsNone(service._worker)
