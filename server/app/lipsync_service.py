from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any

from .config import Settings

logger = logging.getLogger(__name__)


class VisualLipSyncError(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.status_code = status_code


class VisualLipSyncService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        default_model_path = Path(__file__).resolve().parents[1] / "models" / "wav2lip" / "wav2lip_gan.pth"
        configured_model_path = settings.wav2lip_model_path
        self.model_path = (
            Path(configured_model_path).expanduser().resolve()
            if configured_model_path
            else default_model_path
        )
        self.yunet_path = (
            Path(__file__).resolve().parents[1] / "models" / "wav2lip" / "face_detection_yunet_2023mar.onnx"
        )
        self.worker_script = Path(__file__).resolve().with_name("lipsync_worker.py")
        self.restore_model_path = (
            Path(__file__).resolve().parents[1] / "models" / "wav2lip" / f"{settings.lipsync_restore_model}.onnx"
        )

    def is_available(self) -> bool:
        return (
            self.model_path.is_file()
            and self.yunet_path.is_file()
            and self.worker_script.is_file()
            and self.settings.indicf5_python_executable.is_file()
        )

    def apply_lipsync(
        self,
        source_video_path: Path,
        audio_path: Path,
        output_video_path: Path,
        segments: list[dict[str, Any]],
        full_audio_path: Path | None = None,
        batch_size: int = 32,
        smooth_window: int = 5,
        timeout_seconds: float = 600.0,
    ) -> dict[str, Any]:
        if not self.model_path.is_file():
            raise VisualLipSyncError(f"Wav2Lip model checkpoint not found at: {self.model_path}", 404)
        if not self.yunet_path.is_file():
            raise VisualLipSyncError(f"YuNet face detector not found at: {self.yunet_path}", 404)
        if not source_video_path.is_file():
            raise VisualLipSyncError(f"Source video not found: {source_video_path}", 404)
        if not audio_path.is_file():
            raise VisualLipSyncError(f"Audio file not found: {audio_path}", 404)

        payload = {
            "model_path": str(self.model_path),
            "yunet_path": str(self.yunet_path),
            "source_video": str(source_video_path),
            "audio_path": str(audio_path),
            "output_video": str(output_video_path),
            "full_audio_path": str(full_audio_path) if full_audio_path is not None else None,
            "segments": segments,
            "batch_size": batch_size,
            "smooth_window": smooth_window,
        }
        if self.settings.lipsync_face_restore and self.restore_model_path.is_file():
            payload["restore_model_path"] = str(self.restore_model_path)
            payload["restore_strength"] = self.settings.lipsync_restore_strength

        try:
            proc = subprocess.Popen(
                [
                    str(self.settings.indicf5_python_executable),
                    str(self.worker_script),
                    "--stdin",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            stdout, stderr = proc.communicate(input=json.dumps(payload), timeout=timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            raise VisualLipSyncError("Visual lip-sync processing timed out.", 504) from exc
        except OSError as exc:
            raise VisualLipSyncError("Failed to start isolated visual lip-sync worker.", 500) from exc

        if proc.returncode != 0:
            logger.error("Visual lip sync worker failed (code %d):\n%s", proc.returncode, stderr)
            raise VisualLipSyncError(
                f"Visual lip-sync failed: {stderr[-500:] if stderr else 'Unknown error'}",
                500,
            )

        # Third-party libraries occasionally print to stdout; the reply is the last JSON line.
        json_lines = [line for line in stdout.splitlines() if line.strip().startswith("{")]
        try:
            result = json.loads(json_lines[-1] if json_lines else stdout.strip())
        except json.JSONDecodeError as exc:
            logger.error("Invalid JSON from lip-sync worker: %s\nStderr: %s", stdout, stderr)
            raise VisualLipSyncError("Invalid response from visual lip-sync worker.", 500) from exc

        if not result.get("ok"):
            raise VisualLipSyncError(
                result.get("error", "Visual lip-sync worker reported failure."),
                500,
            )

        return result

