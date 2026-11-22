from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import numpy as np

from .config import Settings
from .media_service import MediaProcessingError, extract_segment
from .transcription_service import TranscriptionSegmentResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    speaker_id: str
    overlaps: tuple[str, ...] = ()


@dataclass(frozen=True)
class SegmentSpeakerAssignment:
    speaker_id: str | None
    overlapping_speakers: tuple[str, ...]
    ambiguous: bool


@dataclass(frozen=True)
class SpeakerReference:
    speaker_id: str
    audio_path: Path
    transcript: str
    start: float
    end: float
    quality: str


@dataclass(frozen=True)
class SpeakerRegistryEntry:
    speaker_id: str
    turns: tuple[SpeakerTurn, ...]
    segment_indexes: tuple[int, ...]
    reference: SpeakerReference | None
    quality_status: str
    generation_status: str = "pending"
    timing_warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReferenceSelection:
    assignments: list[SegmentSpeakerAssignment]
    references: dict[str, SpeakerReference]
    registry: list[SpeakerRegistryEntry]
    warnings: list[str]
    diarization_used: bool


class SpeakerReferenceError(MediaProcessingError):
    pass


class SpeakerDiarizationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._worker: subprocess.Popen[str] | None = None
        self._stderr_file = None
        self._lock = Lock()
        self.device: str | None = None

    def assign(
        self,
        audio_path: Path,
        segments: list[TranscriptionSegmentResult],
        turns: list[SpeakerTurn] | None = None,
    ) -> tuple[list[SegmentSpeakerAssignment], list[SpeakerTurn]]:
        """Map transcription segments to diarized speakers.

        Pass ``turns`` when diarization was already run (e.g. concurrently with
        transcription). Unmapped or ambiguous segments are returned as-is; the
        reference selector resolves them.
        """
        if turns is None:
            turns = self.diarize(audio_path)
        if not turns:
            raise SpeakerReferenceError("Speaker diarization found no identifiable speakers.")
        return _assign_segments(segments, turns), turns

    def diarize(self, audio_path: Path) -> list[SpeakerTurn]:
        token = self._require_ready()
        return self._run_worker(audio_path, token=token)

    def warm_up(self) -> None:
        """Start the worker and load the pyannote pipeline ahead of the first job."""
        token = self._require_ready()
        with self._lock:
            response = self._request({"ping": True}, token)
        self.device = response.get("device")
        logger.info("Diarization worker ready on %s.", self.device)

    def release(self) -> None:
        """Stop the worker process so its GPU memory goes back to the other stages."""
        with self._lock:
            process, self._worker = self._worker, None
            if process is not None and process.poll() is None:
                try:
                    process.stdin.close()
                    process.wait(timeout=10)
                except Exception:
                    process.kill()

    def _require_ready(self) -> str:
        if not self.settings.diarization_python_executable.is_file():
            raise SpeakerReferenceError(
                "Speaker diarization is unavailable. Create the dedicated diarization "
                "environment with server/requirements-diarization.txt."
            )
        token = (
            getattr(self.settings, "hf_token", None)
            or os.environ.get("HF_TOKEN")
            or os.environ.get("HUGGINGFACE_HUB_TOKEN")
            or os.environ.get("PYANNOTE_AUTH_TOKEN")
        )
        if not token:
            cached_token_path = Path.home() / ".cache" / "huggingface" / "token"
            if cached_token_path.is_file():
                try:
                    token = cached_token_path.read_text(encoding="utf-8").strip()
                except Exception:
                    pass

        if not token:
            raise SpeakerReferenceError(
                "Speaker diarization requires a Hugging Face read token in HF_TOKEN "
                "after accepting the community-1 model conditions."
            )
        return token

    def _run_worker(self, audio_path: Path, token: str | None = None) -> list[SpeakerTurn]:
        with self._lock:
            response = self._request({"audio_path": str(audio_path)}, token)
        return [
            SpeakerTurn(
                start=float(item["start"]),
                end=float(item["end"]),
                speaker_id=str(item["speaker_id"]),
                overlaps=tuple(str(value) for value in item.get("overlaps", [])),
            )
            for item in response["turns"]
        ]

    def _request(self, payload: dict, token: str | None) -> dict:
        stderr_path = self.settings.job_output_dir / "diarization-worker.log"
        stderr_path.parent.mkdir(parents=True, exist_ok=True)
        if self._worker is None or self._worker.poll() is not None:
            if self._stderr_file is not None:
                self._stderr_file.close()
            self._stderr_file = stderr_path.open("a", encoding="utf-8")
            env = dict(os.environ)
            if token:
                env["HF_TOKEN"] = token
            env["DIARIZATION_MODEL_ID"] = self.settings.diarization_model_id
            self._worker = subprocess.Popen(
                [
                    str(self.settings.diarization_python_executable),
                    str(Path(__file__).with_name("diarization_worker.py")),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self._stderr_file,
                text=True,
                encoding="utf-8",
                bufsize=1,
                env=env,
            )
        assert self._worker.stdin is not None
        assert self._worker.stdout is not None
        try:
            self._worker.stdin.write(json.dumps(payload) + "\n")
            self._worker.stdin.flush()
            line = self._worker.stdout.readline()
        except OSError:
            line = ""
        if not line:
            self._worker = None
            detail = _read_worker_diagnostic(stderr_path)
            logger.error("Diarization worker stopped: %s", detail)
            raise SpeakerReferenceError(
                "The diarization worker stopped unexpectedly. "
                f"Diagnostic: {detail}"
            )
        try:
            response = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SpeakerReferenceError("The diarization worker returned invalid data.") from exc
        if not response.get("ok"):
            detail = str(response.get("error", "Speaker diarization failed."))
            logger.error("Diarization worker reported failure: %s", detail)
            raise SpeakerReferenceError(detail)
        return response


def _read_worker_diagnostic(path: Path) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return "No worker diagnostic was available."
    if not content:
        return "No worker diagnostic was available."
    for secret in (
        os.environ.get("HF_TOKEN"),
        os.environ.get("HUGGINGFACE_HUB_TOKEN"),
        os.environ.get("PYANNOTE_AUTH_TOKEN"),
    ):
        if secret:
            content = content.replace(secret, "[redacted-token]")
    return content[-1000:]


def _assign_segments(
    segments: list[TranscriptionSegmentResult],
    turns: list[SpeakerTurn],
) -> list[SegmentSpeakerAssignment]:
    assignments: list[SegmentSpeakerAssignment] = []
    for segment in segments:
        overlap_by_speaker: dict[str, float] = {}
        for turn in turns:
            overlap = max(0.0, min(segment.end, turn.end) - max(segment.start, turn.start))
            if overlap:
                overlap_by_speaker[turn.speaker_id] = (
                    overlap_by_speaker.get(turn.speaker_id, 0.0) + overlap
                )
        ranked = sorted(overlap_by_speaker.items(), key=lambda item: item[1], reverse=True)
        speaker_ids = tuple(item[0] for item in ranked)
        if not ranked:
            assignments.append(SegmentSpeakerAssignment(None, (), True))
            continue
        ambiguous = len(ranked) > 1 and ranked[1][1] >= ranked[0][1] * 0.8
        assignments.append(
            SegmentSpeakerAssignment(
                None if ambiguous else ranked[0][0],
                speaker_ids,
                ambiguous,
            )
        )
    return assignments


class AutomaticReferenceSelector:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.diarization = SpeakerDiarizationService(settings)

    def select(
        self,
        audio_path: Path,
        segments: list[TranscriptionSegmentResult],
        output_directory: Path,
        turns: list[SpeakerTurn] | None = None,
    ) -> ReferenceSelection:
        if turns is None:
            assignments, turns = self.diarization.assign(audio_path, segments)
        else:
            assignments, turns = self.diarization.assign(audio_path, segments, turns)
        warnings: list[str] = []
        assignments = _resolve_assignments(segments, assignments, turns, warnings)

        grouped: dict[str, list[tuple[TranscriptionSegmentResult, int]]] = {
            speaker_id: [] for speaker_id in {turn.speaker_id for turn in turns}
        }
        for index, (segment, assignment) in enumerate(zip(segments, assignments)):
            assert assignment.speaker_id is not None
            grouped.setdefault(assignment.speaker_id, []).append((segment, index))
        speaker_ids = sorted(grouped)

        references: dict[str, SpeakerReference] = {}
        registry: list[SpeakerRegistryEntry] = []
        reference_directory = output_directory / "references"
        reference_directory.mkdir(parents=True, exist_ok=True)
        for speaker_id in speaker_ids:
            windows = [
                window
                for window in (self._reference_window(segment) for segment, _ in grouped[speaker_id])
                if window is not None
            ]
            # Prefer the longest window up to reference_max_seconds: enough voice
            # for similarity without inflating every IndicF5 call.
            windows.sort(key=lambda window: window[1] - window[0], reverse=True)
            selected = next(
                (w for w in windows if self._is_clean_candidate(audio_path, w[0], w[1], w[2])),
                None,
            )
            relaxed = False
            if selected is None:
                # Second pass with a lower energy bar before giving up on a speaker.
                selected = next(
                    (
                        w
                        for w in windows
                        if self._is_clean_candidate(audio_path, w[0], w[1], w[2], min_active_ratio=0.03)
                    ),
                    None,
                )
                relaxed = selected is not None
            reference: SpeakerReference | None = None
            quality = "insufficient"
            if selected:
                ref_start, ref_end, ref_text = selected
                safe_id = "".join(
                    char if char.isalnum() or char in "-_" else "_" for char in speaker_id
                )
                reference_path = reference_directory / f"{safe_id}.wav"
                extract_segment(audio_path, reference_path, ref_start, ref_end)
                quality = (
                    "low energy; voice similarity may be reduced"
                    if relaxed
                    else "usable; short references may reduce voice similarity"
                )
                reference = SpeakerReference(
                    speaker_id,
                    reference_path,
                    ref_text,
                    ref_start,
                    ref_end,
                    quality,
                )
                references[speaker_id] = reference
                if ref_end - ref_start < 1.5:
                    warnings.append(f"{speaker_id} appears briefly; voice similarity may be unreliable.")
                if relaxed:
                    warnings.append(
                        f"{speaker_id} only had a quiet reference sample; voice similarity may be reduced."
                    )
            else:
                warnings.append(
                    f"{speaker_id} has no sufficiently clean reference sample; "
                    "another speaker's reference will not be substituted."
                )
            speaker_turns = tuple(turn for turn in turns if turn.speaker_id == speaker_id)
            registry.append(
                SpeakerRegistryEntry(
                    speaker_id,
                    speaker_turns,
                    tuple(index for _, index in grouped[speaker_id]),
                    reference,
                    quality,
                )
            )

        (output_directory / "references.json").write_text(
            json.dumps(
                [
                    {
                        "speaker_id": entry.speaker_id,
                        "turns": [turn.__dict__ for turn in entry.turns],
                        "segment_indexes": entry.segment_indexes,
                        "reference_audio_path": str(entry.reference.audio_path) if entry.reference else None,
                        "reference_transcript": entry.reference.transcript if entry.reference else None,
                        "quality_status": entry.quality_status,
                    }
                    for entry in registry
                ],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return ReferenceSelection(assignments, references, registry, warnings, True)

    def _reference_window(
        self, segment: TranscriptionSegmentResult
    ) -> tuple[float, float, str] | None:
        """Return (start, end, exact transcript) for a usable reference span.

        Segments longer than reference_max_seconds are cut at a word boundary,
        and the transcript is rebuilt from those words so it still matches the audio.
        """
        min_s = self.settings.reference_min_seconds
        max_s = self.settings.reference_max_seconds
        duration = segment.end - segment.start
        text = segment.text.strip()
        if duration < min_s or not text:
            return None
        if duration <= max_s:
            return segment.start, segment.end, text
        cut = _pause_cut(segment, max_s, min_s)
        if cut is not None:
            end, kept = cut
            transcript = " ".join(str(w["word"]).strip() for w in kept if str(w["word"]).strip())
            if transcript:
                return segment.start, end, transcript
        # No pause to cut at: the whole segment ends at a natural boundary, so
        # accept it up to 8s rather than cut through a word.
        if duration <= 8.0:
            return segment.start, segment.end, text
        # Last resort for long unbroken speech: cut after a word anyway.
        kept = [w for w in segment.words if float(w["end"]) - segment.start <= max_s]
        if len(kept) >= 2:
            end = min(segment.end, float(kept[-1]["end"]) + 0.05)
            transcript = " ".join(str(w["word"]).strip() for w in kept if str(w["word"]).strip())
            if end - segment.start >= min_s and transcript:
                return segment.start, end, transcript
        return None

    @staticmethod
    def _is_clean_candidate(
        audio_path: Path,
        start: float,
        end: float,
        text: str,
        min_active_ratio: float = 0.08,
    ) -> bool:
        if end - start <= 0 or not text.strip():
            return False
        try:
            with tempfile.TemporaryDirectory() as directory:
                candidate = Path(directory) / "candidate.wav"
                extract_segment(audio_path, candidate, start, end)
                with wave.open(str(candidate), "rb") as wav_file:
                    frames = wav_file.readframes(wav_file.getnframes())
            samples = np.frombuffer(frames, dtype="<i2")
            if samples.size == 0:
                return False
            return float(np.mean(np.abs(samples.astype(np.int32)) >= 500)) >= min_active_ratio
        except (OSError, MediaProcessingError, ValueError, wave.Error):
            return False


_MIN_PAUSE_S = 0.12


def _pause_cut(
    segment: TranscriptionSegmentResult, max_s: float, min_s: float
) -> tuple[float, list[dict]] | None:
    """Pick where to end a shortened reference so it does not stop mid-speech.

    IndicF5 continues the reference audio straight into the new line, so a
    reference that ends on a half-spoken word makes every generated line start
    with that fragment. Cut in the widest pause (prefer one after punctuation)
    before max_s, and never past the start of the next word.
    """
    words = list(segment.words)
    best: tuple[float, float, int] | None = None  # (score, end, word count)
    for index, word in enumerate(words):
        word_end = float(word["end"])
        if word_end - segment.start > max_s:
            break
        if index < 1 or word_end - segment.start < min_s:
            continue
        next_start = float(words[index + 1]["start"]) if index + 1 < len(words) else segment.end + 0.3
        gap = max(0.0, next_start - word_end)
        punctuated = str(word["word"]).strip()[-1:] in ".,!?;:"
        if gap < _MIN_PAUSE_S and not (punctuated and gap >= 0.05):
            continue
        # Wider pauses and sentence ends first; later cuts win ties (more voice).
        score = min(gap, 0.5) + (0.3 if punctuated else 0.0) + 0.01 * index
        end = min(segment.end, word_end + min(0.15, gap / 2))
        if best is None or score > best[0]:
            best = (score, end, index + 1)
    if best is None:
        return None
    return best[1], words[: best[2]]


def _resolve_assignments(
    segments: list[TranscriptionSegmentResult],
    assignments: list[SegmentSpeakerAssignment],
    turns: list[SpeakerTurn],
    warnings: list[str],
) -> list[SegmentSpeakerAssignment]:
    """Give every segment a speaker instead of failing the whole job.

    Ambiguous overlaps go to the dominant speaker; segments with no diarized
    overlap go to the nearest turn. Both are reported as warnings.
    """
    resolved: list[SegmentSpeakerAssignment] = []
    for index, (segment, assignment) in enumerate(zip(segments, assignments)):
        if assignment.speaker_id is not None:
            resolved.append(assignment)
            continue
        if assignment.overlapping_speakers:
            speaker = assignment.overlapping_speakers[0]
            warnings.append(
                f"Segment {index} overlaps {', '.join(assignment.overlapping_speakers)}; "
                f"assigned to the dominant speaker {speaker}. Review this line."
            )
        else:
            midpoint = (segment.start + segment.end) / 2

            def distance(turn: SpeakerTurn) -> float:
                if turn.start <= midpoint <= turn.end:
                    return 0.0
                return min(abs(turn.start - midpoint), abs(turn.end - midpoint))

            speaker = min(turns, key=distance).speaker_id
            warnings.append(
                f"Segment {index} had no diarized speaker; assigned to the nearest speaker {speaker}."
            )
        resolved.append(
            SegmentSpeakerAssignment(speaker, assignment.overlapping_speakers, assignment.ambiguous)
        )
    return resolved
