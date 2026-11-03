from __future__ import annotations

from pathlib import Path
import json
import logging
import os
import subprocess
from threading import Event, Lock, Thread
from typing import Any
import math
import wave

import numpy as np

from .config import Settings
from .sync_service import estimate_telugu_duration

logger = logging.getLogger(__name__)

INDICF5_SAMPLE_RATE = 24_000
SUPPORTED_REFERENCE_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac"}


class IndicF5Error(Exception):
    """A safe, user-facing IndicF5 failure."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code


class IndicF5TTSService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any | None = None
        self._model_lock = Lock()
        self._inference_lock = Lock()
        self._worker: subprocess.Popen[str] | None = None
        self.last_metrics: dict[str, Any] = {}

    def synthesize(
        self,
        text: str,
        reference_audio_path: Path,
        reference_transcript: str,
        output_path: Path,
        target_duration: float | None = None,
        speed: float | None = None,
    ) -> Path:
        self._validate_inputs(text, reference_audio_path, reference_transcript)
        model = self._get_model()

        if speed is None:
            ref_bytes = max(1, len(reference_transcript.strip().encode("utf-8")))
            gen_bytes = max(1, len(text.strip().encode("utf-8")))
            if target_duration is not None and target_duration > 0:
                try:
                    with wave.open(str(reference_audio_path), "rb") as wf:
                        ref_dur = wf.getnframes() / wf.getframerate()
                except Exception:
                    ref_dur = target_duration
                raw_predicted = (ref_dur / ref_bytes) * gen_bytes
                calibrated = raw_predicted / target_duration
                speed = max(1.0, min(3.0, round(calibrated, 2)))
            else:
                speed = 2.2

        try:
            with self._inference_lock:
                if model is None:
                    worker_res = self._run_worker(
                        text,
                        reference_audio_path,
                        reference_transcript,
                        output_path,
                        speed=speed,
                    )
                    self.last_metrics = worker_res
                else:
                    if hasattr(model, "config"):
                        model.config.speed = speed
                    import time
                    t0 = time.perf_counter()
                    audio = model(
                        text.strip(),
                        ref_audio_path=str(reference_audio_path),
                        ref_text=reference_transcript.strip(),
                    )
                    infer_time = time.perf_counter() - t0
                    normalized = self._normalize_audio(audio)
                    import soundfile as sf

                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    sf.write(
                        str(output_path),
                        normalized,
                        samplerate=INDICF5_SAMPLE_RATE,
                        format="WAV",
                        subtype="PCM_16",
                    )
                    self.last_metrics = {
                        "ok": True,
                        "init_time_s": 0.0,
                        "infer_time_s": round(infer_time, 3),
                        "device": "in-process",
                        "speed_applied": speed,
                    }
        except RuntimeError as exc:
            if "out of memory" in str(exc).lower():
                raise IndicF5Error(
                    "IndicF5 ran out of memory. Retry with CPU inference or shorter audio.",
                    507,
                ) from exc
            raise IndicF5Error("IndicF5 speech generation failed.") from exc
        except IndicF5Error:
            raise
        except Exception as exc:
            raise IndicF5Error("IndicF5 speech generation failed.") from exc

        return output_path

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model

        with self._model_lock:
            if self._model is not None:
                return self._model
            try:
                from transformers import AutoModel
            except ModuleNotFoundError as exc:
                if not self.settings.indicf5_python_executable.is_file():
                    raise IndicF5Error(
                        "IndicF5 dependencies are not installed and its isolated environment is unavailable."
                    ) from exc
                return None

            try:
                kwargs: dict[str, Any] = {
                    "trust_remote_code": True,
                }
                if self.settings.indicf5_cache_dir:
                    kwargs["cache_dir"] = self.settings.indicf5_cache_dir
                kwargs["revision"] = self.settings.indicf5_revision
                kwargs["local_files_only"] = self.settings.indicf5_local_files_only
                self._model = AutoModel.from_pretrained(
                    self.settings.indicf5_model_id,
                    **kwargs,
                )
            except OSError as exc:
                raise IndicF5Error(
                    "IndicF5 model weights are unavailable or access was denied."
                ) from exc
            except RuntimeError as exc:
                if "out of memory" in str(exc).lower():
                    raise IndicF5Error(
                        "IndicF5 could not load because the device ran out of memory.",
                        507,
                    ) from exc
                raise IndicF5Error("IndicF5 model could not be loaded.") from exc
            except Exception as exc:
                raise IndicF5Error("IndicF5 model could not be loaded.") from exc
            return self._model

    def _run_worker(
        self,
        text: str,
        reference_audio_path: Path,
        reference_transcript: str,
        output_path: Path,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        if self._worker is None or self._worker.poll() is not None:
            try:
                self._worker = subprocess.Popen(
                    [
                        str(self.settings.indicf5_python_executable),
                        str(Path(__file__).with_name("indicf5_worker.py")),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    cwd=str(Path(__file__).resolve().parents[1]),
                    env={**dict(os.environ), "HF_HUB_OFFLINE": "1"},
                )
            except OSError as exc:
                raise IndicF5Error("The isolated IndicF5 environment could not be started.") from exc

        assert self._worker.stdin is not None
        assert self._worker.stdout is not None
        request = {
            "text": text,
            "reference_audio_path": str(reference_audio_path),
            "reference_transcript": reference_transcript,
            "output_path": str(output_path),
            "model_id": self.settings.indicf5_model_id,
            "cache_dir": self.settings.indicf5_cache_dir,
            "revision": self.settings.indicf5_revision,
            "local_files_only": self.settings.indicf5_local_files_only,
            "speed": speed,
        }
        try:
            self._worker.stdin.write(json.dumps(request) + "\n")
            self._worker.stdin.flush()
            response_text: list[str] = []
            read_error: list[BaseException] = []
            completed = Event()

            def read_response() -> None:
                try:
                    response_text.append(self._worker.stdout.readline())
                except BaseException as exc:
                    read_error.append(exc)
                finally:
                    completed.set()

            Thread(target=read_response, daemon=True).start()
            if not completed.wait(self.settings.indicf5_worker_timeout_seconds):
                worker = self._worker
                self._worker = None
                if worker.poll() is None:
                    worker.kill()
                    worker.wait(timeout=10)
                logger.error(
                    "IndicF5 worker timed out after %.1f seconds.",
                    self.settings.indicf5_worker_timeout_seconds,
                )
                raise IndicF5Error(
                    "IndicF5 speech generation timed out. The isolated worker was stopped; "
                    "retry the job or use shorter dialogue segments."
                )
            if read_error:
                raise OSError("IndicF5 worker response could not be read.") from read_error[0]
            response = json.loads(response_text[0])
        except (OSError, json.JSONDecodeError) as exc:
            self._worker = None
            raise IndicF5Error("The isolated IndicF5 worker failed.") from exc
        if not response.get("ok"):
            raise IndicF5Error(str(response.get("error", "IndicF5 speech generation failed.")))
        return response

    def release_worker(self) -> None:
        """Safely release the worker subprocess and reclaim GPU VRAM."""
        with self._inference_lock:
            if self._worker is not None:
                try:
                    if self._worker.poll() is None:
                        self._worker.terminate()
                        self._worker.wait(timeout=5)
                except Exception:
                    pass
                self._worker = None

    @staticmethod
    def _validate_inputs(
        text: str,
        reference_audio_path: Path,
        reference_transcript: str,
    ) -> None:
        if not text.strip():
            raise IndicF5Error("Telugu text is required.", 422)
        if len(text) > 20_000:
            raise IndicF5Error("Telugu text is too long.", 422)
        if not reference_transcript.strip():
            raise IndicF5Error("The exact reference transcript is required.", 422)
        if len(reference_transcript) > 20_000:
            raise IndicF5Error("The reference transcript is too long.", 422)
        if reference_audio_path.suffix.lower() not in SUPPORTED_REFERENCE_EXTENSIONS:
            raise IndicF5Error(
                "Unsupported reference audio format. Use WAV, MP3, M4A, or FLAC.",
                415,
            )
        if not reference_audio_path.is_file() or reference_audio_path.stat().st_size == 0:
            raise IndicF5Error("The reference audio file is empty or unavailable.", 422)
        if reference_audio_path.suffix.lower() == ".wav":
            try:
                with wave.open(str(reference_audio_path), "rb") as wav_file:
                    if wav_file.getnframes() == 0 or wav_file.getframerate() <= 0:
                        raise IndicF5Error("The reference WAV contains no audio.", 422)
            except IndicF5Error:
                raise
            except (wave.Error, EOFError) as exc:
                raise IndicF5Error("The reference WAV file is invalid.", 422) from exc

    @staticmethod
    def _normalize_audio(audio: Any) -> np.ndarray:
        values = np.asarray(audio)
        if values.size == 0:
            raise IndicF5Error("IndicF5 returned empty audio.")
        if values.ndim > 1:
            values = np.squeeze(values)
        if values.ndim != 1:
            raise IndicF5Error("IndicF5 returned audio in an unsupported shape.")
        if np.issubdtype(values.dtype, np.integer):
            info = np.iinfo(values.dtype)
            values = values.astype(np.float32) / max(abs(info.min), info.max)
        else:
            values = values.astype(np.float32)
        if not np.isfinite(values).all():
            raise IndicF5Error("IndicF5 returned invalid audio samples.")
        peak = float(np.max(np.abs(values)))
        if peak > 1.0:
            values = values / peak
        return np.clip(values, -1.0, 1.0)
