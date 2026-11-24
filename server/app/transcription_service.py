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


_SR = 16_000


def _to_result(segment: Any, offset: float = 0.0) -> TranscriptionSegmentResult | None:
    text = str(segment.text).strip()
    if not text:
        return None
    words_list: list[dict[str, Any]] = []
    for w in getattr(segment, "words", None) or []:
        words_list.append({
            "word": str(w.word).strip(),
            "start": round(float(w.start) + offset, 3),
            "end": round(float(w.end) + offset, 3),
            "probability": round(float(getattr(w, "probability", 1.0)), 3),
        })
    # Anchor start and end to physical spoken words to eliminate dead silence desync
    if words_list:
        raw_onset = words_list[0]["start"]
        # Retain micro-lead (up to 30ms) so unvoiced plosives/consonants are not clipped
        lead_buf = min(0.03, max(0.0, raw_onset - (float(segment.start) + offset)))
        start = round(raw_onset - lead_buf, 3)
        end = round(words_list[-1]["end"], 3)
    else:
        start = round(float(segment.start) + offset, 3)
        end = round(float(segment.end) + offset, 3)
    return TranscriptionSegmentResult(start=start, end=end, text=text, words=tuple(words_list))


def uncovered_speech(
    audio: Any,
    segments: list[TranscriptionSegmentResult],
    min_speech_s: float = 0.6,
    margin_s: float = 0.15,
) -> list[tuple[float, float]]:
    """Spans with clear voice energy that no transcribed segment covers."""
    import numpy as np

    frame = int(_SR * 0.02)
    n = len(audio) // frame
    if n == 0:
        return []
    rms = np.sqrt(np.mean(np.square(audio[: n * frame].reshape(n, frame)), axis=1))
    loud = float(np.percentile(rms, 95))
    if loud <= 1e-4:
        return []
    voiced = rms > loud * 0.1  # -20 dB below the loud parts of the vocal stem
    covered = np.zeros(n, dtype=bool)
    for segment in segments:
        a = max(0, int((segment.start - margin_s) / 0.02))
        b = min(n, int((segment.end + margin_s) / 0.02) + 1)
        covered[a:b] = True
    spans: list[tuple[float, float]] = []
    index = 0
    while index < n:
        if covered[index]:
            index += 1
            continue
        run_end = index
        while run_end < n and not covered[run_end]:
            run_end += 1
        voiced_frames = np.flatnonzero(voiced[index:run_end])
        if voiced_frames.size * 0.02 >= min_speech_s:
            first = index + int(voiced_frames[0])
            last = index + int(voiced_frames[-1]) + 1
            spans.append((max(index, first - 10) * 0.02, min(run_end, last + 10) * 0.02))
        index = run_end
    return spans


def split_at_pauses(
    segment: TranscriptionSegmentResult,
    sentence_pause_s: float = 0.25,
    any_pause_s: float = 0.6,
) -> list[TranscriptionSegmentResult]:
    """Split a Whisper segment where the speaker actually pauses.

    Whisper groups words freely, so one "line" can hold two sentences with a
    pause between them; the dub then talks through that pause and drifts off the
    lips. Split after a sentence end followed by a short pause, or at any long one.
    """
    words = list(segment.words)
    if len(words) < 2:
        return [segment]
    joiner = " " if " " in segment.text else ""
    pieces: list[list[dict[str, Any]]] = [[words[0]]]
    for previous, word in zip(words, words[1:]):
        gap = float(word["start"]) - float(previous["end"])
        sentence_end = str(previous["word"]).rstrip()[-1:] in ".!?"
        if gap >= any_pause_s or (sentence_end and gap >= sentence_pause_s):
            pieces.append([word])
        else:
            pieces[-1].append(word)
    if len(pieces) == 1:
        return [segment]
    out = []
    for index, piece in enumerate(pieces):
        start = segment.start if index == 0 else float(piece[0]["start"])
        end = segment.end if index == len(pieces) - 1 else float(piece[-1]["end"])
        text = joiner.join(str(w["word"]).strip() for w in piece).strip()
        out.append(TranscriptionSegmentResult(start=round(start, 3), end=round(end, 3), text=text, words=tuple(piece)))
    return out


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
            from faster_whisper.audio import decode_audio

            audio = decode_audio(str(audio_path), sampling_rate=_SR)
            segments, info = model.transcribe(
                audio,
                beam_size=5,
                word_timestamps=True,
                # VAD stops Whisper inventing dialogue over music and silence.
                vad_filter=self.settings.transcription_vad_filter,
            )
            results = [r for r in (_to_result(segment) for segment in segments) if r is not None]
            results = self._fill_gaps(model, audio, results, str(info.language))
            results = [piece for segment in results for piece in split_at_pauses(segment)]
        except Exception as exc:
            raise TranscriptionError("Audio transcription failed.") from exc

        return TranscriptionResult(
            language=str(info.language),
            language_probability=float(info.language_probability),
            segments=results,
        )

    def transcribe_text(self, audio_path: Path, language: str | None) -> str:
        """Plain text of a short clip, used to check generated speech."""
        model = self._get_model()
        segments, _ = model.transcribe(
            str(audio_path),
            language=language,
            beam_size=5,
            vad_filter=False,
            condition_on_previous_text=False,
            # No temperature fallback: on babble it re-decodes up to 5 times (~13 s a take).
            temperature=0.0,
        )
        return " ".join(str(segment.text).strip() for segment in segments).strip()

    @staticmethod
    def _fill_gaps(
        model: Any, audio: Any, results: list[TranscriptionSegmentResult], language: str
    ) -> list[TranscriptionSegmentResult]:
        """Re-transcribe clear speech that Whisper's pass skipped.

        Whisper's 30 s windowing sometimes jumps over a whole sentence (seen on a
        real clip in 4 of 5 Demucs runs), which leaves that part of the video
        undubbed. Each uncovered stretch of speech is transcribed on its own.
        """
        filled = list(results)
        for gap_start, gap_end in uncovered_speech(audio, results):
            clip = audio[int(gap_start * _SR): int(gap_end * _SR)]
            try:
                extra, _ = model.transcribe(
                    clip, beam_size=5, word_timestamps=True, language=language,
                    condition_on_previous_text=False,
                )
                found = [r for r in (_to_result(seg, offset=gap_start) for seg in extra) if r is not None]
            except Exception as exc:  # a failed refill must not lose the main transcript
                logger.warning("Gap re-transcription %.2f-%.2f failed: %s", gap_start, gap_end, exc)
                continue
            if found:
                logger.info("Recovered %d line(s) Whisper skipped at %.2f-%.2fs", len(found), gap_start, gap_end)
            filled.extend(found)
        return sorted(filled, key=lambda segment: segment.start)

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
