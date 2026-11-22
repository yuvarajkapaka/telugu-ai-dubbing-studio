import wave

import numpy as np

from app.sync_service import gated_vocals

SR = 16_000


def _write(path, audio):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((audio * 32767).astype(np.int16).tobytes())


def _read(path):
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32767


def _rms(a, start, end):
    return float(np.sqrt(np.mean(a[int(start * SR):int(end * SR)] ** 2)))


def test_mutes_speech_that_runs_past_the_segment_end(tmp_path):
    rng = np.random.default_rng(0)
    audio = np.zeros(SR * 6, dtype=np.float32)
    audio[SR * 1:int(SR * 3.6)] = rng.normal(0, 0.2, int(SR * 2.6))  # speech 1.0-3.6s
    audio[SR * 5:int(SR * 5.5)] = rng.normal(0, 0.2, SR // 2)        # a laugh at 5.0-5.5s
    _write(tmp_path / "v.wav", audio)
    # Whisper says the line ends at 3.0s, but the voice goes on to 3.6s.
    gated_vocals(tmp_path / "v.wav", [{"start": 1.0, "end": 3.0}], tmp_path / "g.wav")
    out = _read(tmp_path / "g.wav")
    assert _rms(out, 3.2, 3.6) < 0.01   # the run-on is muted
    assert _rms(out, 5.0, 5.5) > 0.1    # the separate laugh is kept
