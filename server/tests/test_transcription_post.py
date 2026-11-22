import numpy as np

from app.transcription_service import TranscriptionSegmentResult, split_at_pauses, uncovered_speech

SR = 16_000


def _seg(words, text=None):
    w = tuple({"word": t, "start": s, "end": e} for s, e, t in words)
    return TranscriptionSegmentResult(w[0]["start"], w[-1]["end"], text or " ".join(x["word"] for x in w), w)


def test_splits_after_sentence_end_with_pause():
    seg = _seg([(7.54, 7.9, "Here's"), (7.9, 8.1, "how."), (8.68, 9.0, "Use"), (9.0, 13.18, "Geckodub.")])
    pieces = split_at_pauses(seg)
    assert [p.text for p in pieces] == ["Here's how.", "Use Geckodub."]
    assert pieces[0].end == 8.1 and pieces[1].start == 8.68


def test_keeps_short_pause_without_sentence_end():
    seg = _seg([(0.0, 0.5, "without"), (0.8, 1.2, "a"), (1.2, 1.6, "reshoot.")])
    assert len(split_at_pauses(seg)) == 1


def test_long_pause_splits_even_mid_sentence():
    seg = _seg([(0.0, 0.5, "well"), (1.3, 1.8, "then")])
    assert len(split_at_pauses(seg)) == 2


def _speech(total_s, spans):
    audio = np.zeros(int(total_s * SR), dtype=np.float32)
    rng = np.random.default_rng(0)
    for a, b in spans:
        audio[int(a * SR):int(b * SR)] = rng.normal(0, 0.2, int(b * SR) - int(a * SR))
    return audio


def test_finds_speech_no_segment_covers():
    audio = _speech(10, [(1, 3), (5, 7)])
    covered = [TranscriptionSegmentResult(1.0, 3.0, "hi")]
    gaps = uncovered_speech(audio, covered)
    assert len(gaps) == 1 and 4.7 <= gaps[0][0] <= 5.0 and 7.0 <= gaps[0][1] <= 7.3


def test_no_gaps_when_everything_is_covered():
    audio = _speech(10, [(1, 3), (5, 7)])
    covered = [TranscriptionSegmentResult(1.0, 3.0, "a"), TranscriptionSegmentResult(5.0, 7.0, "b")]
    assert uncovered_speech(audio, covered) == []
