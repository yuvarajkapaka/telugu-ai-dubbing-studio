from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

from .config import Settings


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

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        model = self._get_model()
        try:
            segments, info = model.transcribe(
                str(audio_path),
                beam_size=5,
                word_timestamps=True,
                vad_filter=False,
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

            try:
                self._model = WhisperModel(
                    self.settings.transcription_model,
                    device="cpu",
                    compute_type="int8",
                )
            except Exception as exc:
                raise TranscriptionError(
                    "The transcription model could not be loaded."
                ) from exc
            return self._model
