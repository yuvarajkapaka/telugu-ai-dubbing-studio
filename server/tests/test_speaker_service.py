import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import Settings
from app.speaker_service import (
    AutomaticReferenceSelector,
    SegmentSpeakerAssignment,
    SpeakerReferenceError,
    SpeakerTurn,
    _assign_segments,
)
from app.transcription_service import TranscriptionSegmentResult


def _segments(count: int) -> list[TranscriptionSegmentResult]:
    return [
        TranscriptionSegmentResult(float(index), float(index + 1), f"Dialogue {index}")
        for index in range(count)
    ]


class SpeakerAssignmentTests(unittest.TestCase):
    def test_dynamic_speaker_counts_are_not_special_cased(self):
        for count in (1, 2, 5, 10):
            segments = _segments(count)
            turns = [
                SpeakerTurn(float(index), float(index + 1), f"speaker-{index + 1}")
                for index in range(count)
            ]
            assignments = _assign_segments(segments, turns)
            self.assertEqual(
                [assignment.speaker_id for assignment in assignments],
                [f"speaker-{index + 1}" for index in range(count)],
            )

    def test_returning_speaker_keeps_the_same_id(self):
        segments = [
            TranscriptionSegmentResult(0, 1, "first"),
            TranscriptionSegmentResult(10, 11, "again"),
        ]
        turns = [SpeakerTurn(0, 1, "speaker-1"), SpeakerTurn(10, 11, "speaker-1")]
        assignments = _assign_segments(segments, turns)
        self.assertEqual([item.speaker_id for item in assignments], ["speaker-1", "speaker-1"])

    def test_overlapping_dialogue_is_exposed_as_ambiguous(self):
        segment = [TranscriptionSegmentResult(0, 2, "overlap")]
        turns = [
            SpeakerTurn(0, 1.5, "speaker-1"),
            SpeakerTurn(0.5, 2, "speaker-2"),
        ]
        assignment = _assign_segments(segment, turns)[0]
        self.assertTrue(assignment.ambiguous)
        self.assertEqual(assignment.speaker_id, None)
        self.assertEqual(assignment.overlapping_speakers, ("speaker-1", "speaker-2"))


class AutomaticReferenceSelectorTests(unittest.TestCase):
    def setUp(self):
        self.selector = AutomaticReferenceSelector(Settings())
        self.segments = _segments(3)
        self.assignments = [
            SegmentSpeakerAssignment("speaker-1", ("speaker-1",), False),
            SegmentSpeakerAssignment("speaker-1", ("speaker-1",), False),
            SegmentSpeakerAssignment("speaker-2", ("speaker-2",), False),
        ]
        self.turns = [
            SpeakerTurn(0, 1, "speaker-1"),
            SpeakerTurn(1, 2, "speaker-1"),
            SpeakerTurn(2, 3, "speaker-2"),
        ]

    def test_reference_uses_exact_source_transcript_and_reuses_speaker(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    self.selector.diarization,
                    "assign",
                    return_value=(self.assignments, self.turns),
                ),
                patch.object(
                    AutomaticReferenceSelector,
                    "_is_clean_candidate",
                    return_value=True,
                ),
                patch("app.speaker_service.extract_segment"),
            ):
                result = self.selector.select(Path("source.wav"), self.segments, Path(directory))

        self.assertEqual(result.references["speaker-1"].transcript, "Dialogue 0")
        self.assertEqual(result.references["speaker-2"].transcript, "Dialogue 2")
        self.assertEqual(result.registry[0].segment_indexes, (0, 1))

    def test_insufficient_reference_is_not_substituted(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    self.selector.diarization,
                    "assign",
                    return_value=(self.assignments, self.turns),
                ),
                patch.object(
                    AutomaticReferenceSelector,
                    "_is_clean_candidate",
                    return_value=False,
                ),
                patch("app.speaker_service.extract_segment"),
            ):
                result = self.selector.select(Path("source.wav"), self.segments, Path(directory))

        self.assertEqual(result.references, {})
        self.assertTrue(any("speaker-1" in warning for warning in result.warnings))
        self.assertEqual(result.registry[0].quality_status, "insufficient")

    def test_diarization_unavailable_blocks_selection(self):
        self.selector.diarization.assign = lambda *_: (_ for _ in ()).throw(
            SpeakerReferenceError("diarization unavailable")
        )
        with self.assertRaisesRegex(SpeakerReferenceError, "unavailable"):
            self.selector.select(Path("source.wav"), self.segments, Path(tempfile.mkdtemp()))


class SpeakerFallbackTests(unittest.TestCase):
    def setUp(self):
        self.selector = AutomaticReferenceSelector(Settings(reference_max_seconds=6.0))

    def test_ambiguous_segment_goes_to_dominant_speaker_with_warning(self):
        segments = [TranscriptionSegmentResult(0, 2, "overlap"), TranscriptionSegmentResult(3, 4, "solo")]
        turns = [
            SpeakerTurn(0, 1.5, "speaker-1"),
            SpeakerTurn(0.5, 2, "speaker-2"),
            SpeakerTurn(3, 4, "speaker-2"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(AutomaticReferenceSelector, "_is_clean_candidate", return_value=True),
                patch("app.speaker_service.extract_segment"),
            ):
                result = self.selector.select(Path("source.wav"), segments, Path(directory), turns=turns)

        self.assertEqual(result.assignments[0].speaker_id, "speaker-1")
        self.assertTrue(any("dominant speaker" in warning for warning in result.warnings))

    def test_long_reference_is_trimmed_at_a_word_boundary(self):
        words = tuple(
            {"word": f"w{index}", "start": index * 1.0, "end": index * 1.0 + 0.9}
            for index in range(10)
        )
        segment = TranscriptionSegmentResult(0.0, 10.0, "full text", words)
        start, end, transcript = self.selector._reference_window(segment)
        self.assertEqual(start, 0.0)
        self.assertLessEqual(end - start, 6.0)
        self.assertEqual(transcript, "w0 w1 w2 w3 w4 w5")

    def test_short_reference_keeps_full_transcript(self):
        segment = TranscriptionSegmentResult(1.0, 4.0, "Hello there")
        self.assertEqual(self.selector._reference_window(segment), (1.0, 4.0, "Hello there"))
