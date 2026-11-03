from __future__ import annotations

import json
import logging
import os
import struct
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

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

    def assign(
        self,
        audio_path: Path,
        segments: list[TranscriptionSegmentResult],
    ) -> tuple[list[SegmentSpeakerAssignment], list[SpeakerTurn]]:
        if not self.settings.diarization_python_executable.is_file():
            raise SpeakerReferenceError(
                "Speaker diarization is unavailable. Create the dedicated diarization "
                "environment with server\\requirements-diarization.txt."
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

        turns = self._run_worker(audio_path, token=token)
        if not turns:
            raise SpeakerReferenceError("Speaker diarization found no identifiable speakers.")
        assignments = _assign_segments(segments, turns)
        if any(assignment.speaker_id is None for assignment in assignments):
            raise SpeakerReferenceError(
                "Some transcription segments could not be mapped to a diarized speaker. "
                "The job was stopped rather than guessing speaker identity."
            )
        return assignments, turns

    def _run_worker(self, audio_path: Path, token: str | None = None) -> list[SpeakerTurn]:
        stderr_path = self.settings.job_output_dir / "diarization-worker.log"
        stderr_path.parent.mkdir(parents=True, exist_ok=True)
        if self._worker is None or self._worker.poll() is not None:
            if self._worker is not None and self._worker.poll() is not None:
                self._worker = None
            self._stderr_file = stderr_path.open("a", encoding="utf-8")
            env = dict(os.environ)
            if token:
                env["HF_TOKEN"] = token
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
        self._worker.stdin.write(json.dumps({"audio_path": str(audio_path)}) + "\n")
        self._worker.stdin.flush()
        line = self._worker.stdout.readline()
        if not line:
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
        return [
            SpeakerTurn(
                start=float(item["start"]),
                end=float(item["end"]),
                speaker_id=str(item["speaker_id"]),
                overlaps=tuple(str(value) for value in item.get("overlaps", [])),
            )
            for item in response["turns"]
        ]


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
        self.diarization = SpeakerDiarizationService(settings)

    def select(
        self,
        audio_path: Path,
        segments: list[TranscriptionSegmentResult],
        output_directory: Path,
    ) -> ReferenceSelection:
        assignments, turns = self.diarization.assign(audio_path, segments)
        if any(assignment.ambiguous for assignment in assignments):
            raise SpeakerReferenceError(
                "At least one dialogue segment overlaps multiple speakers ambiguously. "
                "The segment must be reviewed instead of assigning the wrong voice."
            )

        speaker_ids = sorted({turn.speaker_id for turn in turns})
        grouped: dict[str, list[tuple[TranscriptionSegmentResult, int]]] = {
            speaker_id: [] for speaker_id in speaker_ids
        }
        for index, (segment, assignment) in enumerate(zip(segments, assignments)):
            assert assignment.speaker_id is not None
            grouped[assignment.speaker_id].append((segment, index))

        references: dict[str, SpeakerReference] = {}
        registry: list[SpeakerRegistryEntry] = []
        warnings: list[str] = []
        reference_directory = output_directory / "references"
        reference_directory.mkdir(parents=True, exist_ok=True)
        for speaker_id in speaker_ids:
            candidates = sorted(
                grouped[speaker_id],
                key=lambda item: item[0].end - item[0].start,
                reverse=True,
            )
            selected = next(
                (candidate for candidate in candidates if self._is_clean_candidate(audio_path, candidate[0])),
                None,
            )
            reference: SpeakerReference | None = None
            quality = "insufficient"
            if selected:
                segment, _ = selected
                safe_id = "".join(
                    char if char.isalnum() or char in "-_" else "_" for char in speaker_id
                )
                reference_path = reference_directory / f"{safe_id}.wav"
                extract_segment(audio_path, reference_path, segment.start, segment.end)
                quality = "usable; short references may reduce voice similarity"
                reference = SpeakerReference(
                    speaker_id,
                    reference_path,
                    segment.text,
                    segment.start,
                    segment.end,
                    quality,
                )
                references[speaker_id] = reference
                if segment.end - segment.start < 1.5:
                    warnings.append(f"{speaker_id} appears briefly; voice similarity may be unreliable.")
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

    @staticmethod
    def _is_clean_candidate(audio_path: Path, segment: TranscriptionSegmentResult) -> bool:
        duration = segment.end - segment.start
        if duration < 0.8 or duration > 8.0 or not segment.text.strip():
            return False
        try:
            with tempfile.TemporaryDirectory() as directory:
                candidate = Path(directory) / "candidate.wav"
                extract_segment(audio_path, candidate, segment.start, segment.end)
                with wave.open(str(candidate), "rb") as wav_file:
                    frames = wav_file.readframes(wav_file.getnframes())
            if not frames:
                return False
            samples = struct.unpack("<" + "h" * (len(frames) // 2), frames)
            return sum(1 for sample in samples if abs(sample) >= 500) / len(samples) >= 0.08
        except (OSError, MediaProcessingError, struct.error):
            return False
