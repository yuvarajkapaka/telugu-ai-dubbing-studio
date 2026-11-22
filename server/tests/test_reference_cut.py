from types import SimpleNamespace

from app.speaker_service import _pause_cut


def _segment(words, end):
    return SimpleNamespace(
        start=0.0,
        end=end,
        words=[{"start": s, "end": e, "word": w} for s, e, w in words],
    )


def test_cuts_in_a_pause_not_mid_speech():
    seg = _segment(
        [(0.0, 0.5, "One"), (0.5, 1.0, "two."), (1.4, 2.0, "Three"), (2.0, 2.6, "four"), (2.6, 7.0, "five")],
        7.0,
    )
    end, kept = _pause_cut(seg, max_s=6.0, min_s=0.8)
    assert [w["word"] for w in kept] == ["One", "two."]
    assert 1.0 < end < 1.4  # inside the pause, before "Three" starts


def test_no_pause_returns_none():
    # Continuous speech like the case that leaked "without a-" into every line.
    words = [(i * 0.4, i * 0.4 + 0.4, f"w{i}") for i in range(18)]
    assert _pause_cut(_segment(words, 7.2), max_s=6.0, min_s=0.8) is None


def test_never_ends_past_next_word():
    seg = _segment([(0.0, 0.6, "a"), (0.6, 1.2, "b,"), (1.26, 2.0, "c"), (2.0, 9.0, "d")], 9.0)
    end, _ = _pause_cut(seg, max_s=6.0, min_s=0.8)
    assert end <= 1.26
