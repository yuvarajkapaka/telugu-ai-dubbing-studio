from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.config import Settings
from app.lipsync_service import VisualLipSyncError, VisualLipSyncService
from app.schemas import DubbingJobResponse


class TestVisualLipSync(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings()
        self.service = VisualLipSyncService(self.settings)

    def test_service_initialization(self) -> None:
        self.assertIsNotNone(self.service.model_path)
        self.assertIsNotNone(self.service.yunet_path)
        self.assertIsNotNone(self.service.worker_script)

    def test_missing_files_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            with self.assertRaises(VisualLipSyncError):
                self.service.apply_lipsync(
                    source_video_path=tmp_path / "nonexistent.mp4",
                    audio_path=tmp_path / "nonexistent.wav",
                    output_video_path=tmp_path / "out.mp4",
                    segments=[],
                )

    def test_job_response_schema_lipsync_flag(self) -> None:
        res = DubbingJobResponse(
            job_id="test-123",
            status="completed",
            stage="Completed",
            progress=100,
            target_language="Telugu",
            enable_visual_lipsync=True,
        )
        self.assertTrue(res.enable_visual_lipsync)

    @patch("subprocess.Popen")
    def test_apply_lipsync_passes_full_audio_path(self, mock_popen: MagicMock) -> None:
        mock_proc = MagicMock()
        mock_proc.communicate.return_value = ('{"ok": true, "output_video": "out.mp4"}', "")
        mock_proc.returncode = 0
        mock_popen.return_value = mock_proc

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            src_vid = tmp_path / "src.mp4"
            src_vid.write_bytes(b"dummy video")
            aud = tmp_path / "aud.wav"
            aud.write_bytes(b"dummy audio")
            full_aud = tmp_path / "full.mp4"
            full_aud.write_bytes(b"dummy full audio")
            out_vid = tmp_path / "out.mp4"

            with patch.object(Path, "is_file", return_value=True):
                res = self.service.apply_lipsync(
                    source_video_path=src_vid,
                    audio_path=aud,
                    output_video_path=out_vid,
                    segments=[],
                    full_audio_path=full_aud,
                )
                self.assertTrue(res["ok"])
                call_args = mock_proc.communicate.call_args
                payload = json.loads(call_args[1]["input"])
                self.assertEqual(payload["full_audio_path"], str(full_aud))


if __name__ == "__main__":
    unittest.main()

