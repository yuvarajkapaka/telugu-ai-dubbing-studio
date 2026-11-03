import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from app.sync_service import (
    calculate_sync_plan,
    clamp_to_boundary_pcm,
    compute_effective_slot,
    compute_speech_budget,
    get_timing_guidance,
    gated_vocals,
    trim_silence_wav,
)


class SyncServiceTests(unittest.TestCase):
    def test_compute_speech_budget_scales_with_duration(self):
        short_budget = compute_speech_budget(1.0)
        long_budget = compute_speech_budget(6.0)
        self.assertLess(short_budget["target_words"], long_budget["target_words"])
        self.assertLess(short_budget["target_syllables"], long_budget["target_syllables"])
        self.assertGreaterEqual(short_budget["target_words"], 1)

    def test_get_timing_guidance_returns_actionable_tiers(self):
        g_short = get_timing_guidance(1.2)
        g_long = get_timing_guidance(7.0)
        self.assertIn("Very short", g_short)
        self.assertIn("Longer dialogue", g_long)

    def test_compute_effective_slot_borrows_from_gaps(self):
        segments = [
            {"start": 0.0, "end": 2.0, "speaker_id": "spk1"},
            {"start": 4.0, "end": 6.0, "speaker_id": "spk1"},
        ]
        slot = compute_effective_slot(segments, 0, total_duration_s=10.0)
        # Own duration is 2.0s, gap is 2.0s. Same speaker borrows up to 70% (1.4 capped at 1.2s)
        self.assertGreater(slot, 2.0)
        self.assertLessEqual(slot, 3.2)

    def test_compute_effective_slot_preserves_speaker_transition_buffer(self):
        segments = [
            {"start": 0.0, "end": 2.0, "speaker_id": "spk1"},
            {"start": 3.0, "end": 5.0, "speaker_id": "spk2"},
        ]
        slot = compute_effective_slot(segments, 0, total_duration_s=10.0)
        # 1.0s gap, 250ms buffer preserved, usable 0.75s, borrow 50% = 0.375s
        self.assertGreater(slot, 2.0)
        self.assertLess(slot, 2.75)

    def test_calculate_sync_plan_clamps_to_max_speedup(self):
        plan = calculate_sync_plan(generated_duration_s=10.0, target_duration_s=5.0, max_speedup=1.35)
        self.assertEqual(plan["atempo"], 1.35)
        self.assertTrue(plan["overflow"])

        fit_plan = calculate_sync_plan(generated_duration_s=5.0, target_duration_s=5.0)
        self.assertEqual(fit_plan["atempo"], 1.0)
        self.assertFalse(fit_plan["overflow"])

    def _create_wav(self, path: Path, duration_s: float, framerate: int = 24000, amplitude: int = 10000) -> None:
        n_frames = int(duration_s * framerate)
        samples = (np.ones(n_frames, dtype=np.int16) * amplitude).tobytes()
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(framerate)
            wf.writeframes(samples)

    def test_clamp_to_boundary_pcm_fades_and_truncates(self):
        with tempfile.TemporaryDirectory() as td:
            in_wav = Path(td) / "long.wav"
            out_wav = Path(td) / "clamped.wav"
            self._create_wav(in_wav, 4.0)

            dur, clamped = clamp_to_boundary_pcm(
                in_wav,
                out_wav,
                start_s=0.0,
                allowed_end_s=2.5,
                fade_ms=40,
            )
            self.assertTrue(clamped)
            self.assertLessEqual(dur, 2.52)
            with wave.open(str(out_wav), "rb") as wf:
                actual_dur = wf.getnframes() / wf.getframerate()
            self.assertAlmostEqual(actual_dur, 2.5, places=1)

    def test_gated_vocals_mutes_speech_spans(self):
        with tempfile.TemporaryDirectory() as td:
            vocals_wav = Path(td) / "vocals.wav"
            out_wav = Path(td) / "gated.wav"
            self._create_wav(vocals_wav, 5.0, amplitude=15000)

            segments = [{"start": 1.0, "end": 3.0}]
            gated_vocals(vocals_wav, segments, out_wav, pad_ms=100, fade_ms=50)

            with wave.open(str(out_wav), "rb") as wf:
                data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)

            # In the middle of the speech span (e.g. at 2.0s = frame 48000), amplitude must be 0
            mid_sample = int(2.0 * 24000)
            self.assertEqual(data[mid_sample], 0)

            # Before speech span (at 0.2s = frame 4800), amplitude must be preserved
            early_sample = int(0.2 * 24000)
            self.assertGreater(abs(data[early_sample]), 1000)


if __name__ == "__main__":
    unittest.main()
