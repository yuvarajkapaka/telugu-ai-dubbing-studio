import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

from .config import Settings

logger = logging.getLogger(__name__)


def _register_nvidia_dlls() -> None:
    """Expose pip-installed CUDA 12 libraries (nvidia-cublas-cu12, nvidia-cudnn-cu12)
    to CTranslate2 on Windows; on Linux the wheels' rpath already handles this."""
    if sys.platform != "win32":
        return
    try:
        import nvidia  # namespace package from the nvidia-* wheels
    except ImportError:
        return
    for root in getattr(nvidia, "__path__", []):
        for bin_dir in Path(root).glob("*/bin"):
            try:
                os.add_dll_directory(str(bin_dir))
            except OSError:
                continue
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


_register_nvidia_dlls()


class TranscriptionError(Exception):
    """A safe, user-facing transcription failure."""


@dataclass(frozen=True)
class TranscriptionSegmentResult:
    start: float
    end: float
    text: str
    words: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class TranscriptionResult:
    language: str
    language_probability: float
    segments: list[TranscriptionSegmentResult]


class WhisperTranscriptionService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any | None = None
        self._model_lock = Lock()
        self.device: str | None = None

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        try:
            return self._transcribe(audio_path)
        except TranscriptionError as exc:
            if self.device != "cuda" or (self.settings.transcription_device or "auto").lower() == "cuda":
                raise
            # Missing cuDNN/cuBLAS DLLs often only surface at inference time.
            logger.warning("Whisper CUDA inference failed (%s); retrying on CPU.", exc.__cause__)
            with self._model_lock:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(
                    self.settings.transcription_model, device="cpu", compute_type="int8"
                )
                self.device = "cpu"
            return self._transcribe(audio_path)

    def _transcribe(self, audio_path: Path) -> TranscriptionResult:
        model = self._get_model()
        try:
            segments, info = model.transcribe(
                str(audio_path),
                beam_size=5,
                word_timestamps=True,
                # VAD stops Whisper inventing dialogue over music and silence.
                vad_filter=self.settings.transcription_vad_filter,
            )
            results = []
            for segment in segments:
                words_list: list[dict[str, Any]] = []
                seg_words = getattr(segment, "words", None) or []
                for w in seg_words:
                    words_list.append({
                        "word": str(w.word).strip(),
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                        "probability": round(float(getattr(w, "probability", 1.0)), 3),
                    })

                # Anchor start and end to physical spoken words to eliminate dead silence desync
                if words_list:
                    raw_onset = words_list[0]["start"]
                    # Retain micro-lead (up to 30ms) to ensure unvoiced plosives/consonants are not clipped
                    lead_buf = min(0.03, max(0.0, raw_onset - float(segment.start)))
                    start = round(raw_onset - lead_buf, 3)
                    end = round(words_list[-1]["end"], 3)
                else:
                    start = round(float(segment.start), 3)
                    end = round(float(segment.end), 3)

                results.append(
                    TranscriptionSegmentResult(
                        start=start,
                        end=end,
                        text=str(segment.text).strip(),
                        words=tuple(words_list),
                    )
                )
        except Exception as exc:
            raise TranscriptionError("Audio transcription failed.") from exc

        return TranscriptionResult(
            language=str(info.language),
            language_probability=float(info.language_probability),
            segments=results,
        )

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model

        with self._model_lock:
            if self._model is not None:
                return self._model
            try:
                from faster_whisper import WhisperModel
            except ModuleNotFoundError as exc:
                raise TranscriptionError(
                    "Faster-Whisper is not installed on the server."
                ) from exc

            device = self._resolve_device()
            compute_type = self.settings.transcription_compute_type or (
                "float16" if device == "cuda" else "int8"
            )
            try:
                self._model = WhisperModel(
                    self.settings.transcription_model,
                    device=device,
                    compute_type=compute_type,
                )
            except Exception as exc:
                if device != "cuda":
                    raise TranscriptionError(
                        "The transcription model could not be loaded."
                    ) from exc
                # CUDA/cuDNN problems should degrade to CPU, not fail the job.
                logger.warning("Whisper CUDA load failed (%s); falling back to CPU int8.", exc)
                try:
                    self._model = WhisperModel(
                        self.settings.transcription_model,
                        device="cpu",
                        compute_type="int8",
                    )
                    device = "cpu"
                except Exception as cpu_exc:
                    raise TranscriptionError(
                        "The transcription model could not be loaded."
                    ) from cpu_exc
            self.device = device
            logger.info("Whisper '%s' loaded on %s.", self.settings.transcription_model, device)
            return self._model

    def release(self) -> None:
        """Drop the Whisper model; CTranslate2 frees its GPU memory with it."""
        with self._model_lock:
            self._model = None
        import gc

        gc.collect()

    def warm_up(self) -> None:
        self._get_model()

    def _resolve_device(self) -> str:
        requested = (self.settings.transcription_device or "auto").strip().lower()
        if requested != "auto":
            return requested
        try:
            import ctranslate2

            return "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            return "cpu"
