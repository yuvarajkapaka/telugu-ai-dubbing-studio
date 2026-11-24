"""Review / approve / regenerate / cancel flows of DubbingJobService, with models stubbed."""
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from app.config import Settings
from app.indicf5_service import IndicF5Error
from app.job_service import DubbingJob, DubbingJobService, JobStateError


def write_tone(path: Path, seconds: float, rate: int = 24_000) -> None:
    t = np.arange(int(seconds * rate)) / rate
    samples = (0.3 * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(samples.tobytes())


class FakeTTS:
    """Writes a short tone instead of running IndicF5."""

    def __init__(self, fail_on: str | None = None, gate: threading.Event | None = None):
        self.calls: list[str] = []
        self.fail_on = fail_on
        self.gate = gate
        self.last_metrics = {"device": "fake", "infer_time_s": 0.01}
        self.engines: list[str] = []
        self.native_requests: list[dict] = []
        self.native_error: str | None = None
        self.native_attempts = 0

    def synthesize(self, text, reference_audio, reference_transcript, output_path, target_duration=None, nfe_step=None):
        if self.gate is not None:
            self.gate.wait(5)
        if self.fail_on and self.fail_on in text:
            raise RuntimeError("synthetic TTS failure")
        self.calls.append(text)
        self.engines.append("indicf5")
        self.last_metrics = {"device": "fake", "infer_time_s": 0.01}
        write_tone(Path(output_path), 0.8)
        return output_path

    def synthesize_native(self, text, reference_audio, output_path, voices, gender="auto", target_duration=None):
        if self.native_error:
            self.native_attempts += 1
            raise IndicF5Error(self.native_error)
        if self.gate is not None:
            self.gate.wait(5)
        if self.fail_on and self.fail_on in text:
            raise RuntimeError("synthetic TTS failure")
        self.calls.append(text)
        self.engines.append("native")
        self.native_requests.append({"voices": voices, "gender": gender})
        used = "male" if gender == "auto" else gender
        self.last_metrics = {"device": "fake", "infer_time_s": 0.01, "engine": "native", "voice": voices[used], "gender": used}
        write_tone(Path(output_path), 0.8)
        return output_path

    def steps_for_slot(self, slot):
        return 16

    def release_worker(self):
        pass


class FakeChecker:
    """Scores takes from a script instead of running Whisper (default: every take passes)."""

    def __init__(self, scores: list[float | None] | None = None):
        self.scores = list(scores or [])
        self.calls: list[str] = []

    def score(self, audio_path, expected, target_language):
        self.calls.append(Path(audio_path).name)
        return (self.scores.pop(0) if self.scores else 1.0), "heard"


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = Settings(
            job_output_dir=root / "jobs",
            voice_library_dir=root / "voices",
            glossary_path=root / "glossary.json",
            preload_models_on_startup=False,
            job_keep_intermediates=False,
        )
        self.service = DubbingJobService(self.settings)
        self.tts = FakeTTS()
        self.service.tts_service = self.tts
        self.settings.tts_takes_per_line = 3
        self.checker = FakeChecker()
        self.service.take_checker = self.checker
        self.render_calls: list[list] = []

        def fake_render(video, generated, output, level, background):
            self.render_calls.append([str(p) for p, _ in generated])
            Path(output).write_bytes(b"mp4")

        self.patches = [
            patch("app.job_service.render_dubbed_video", side_effect=fake_render),
            patch.object(DubbingJobService, "_analyse", self.fake_analyse),
            patch.object(DubbingJobService, "_translate", self.fake_translate),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.service.executor.shutdown(wait=True)
        self.tmp.cleanup()

    # --- stand-ins for the GPU analysis and the LLM translation stages
    def fake_analyse(self, job):
        reference = job.directory / "references" / "speaker-1.wav"
        write_tone(reference, 3.0)
        job.speaker_registry = [{"speaker_id": "speaker-1", "voice_id": None}]
        job.context.update({
            "total_duration_s": 10.0,
            "background_file": None,
            "references": {"speaker-1": {"audio_file": "references/speaker-1.wav", "transcript": "hello there"}},
            "stage_timings": {},
            "devices": {},
        })
        return None, None

    def fake_translate(self, job, transcription, selection):
        job.segments = [
            {"id": i, "start": i * 3.0, "end": i * 3.0 + 2.0, "slot_duration": 2.5,
             "original_text": f"line {i}", "translated_text": f"తెలుగు {i}", "speaker_id": "speaker-1"}
            for i in range(3)
        ]

    def make_job(self, review: bool, voice_engine: str | None = None) -> DubbingJob:
        upload = Path(self.tmp.name) / "upload.mp4"
        upload.write_bytes(b"video")
        return self.service.create_job(
            upload, 0.0, "auto", require_review=review, video_name="clip.mp4", voice_engine=voice_engine,
        )

    def wait_for(self, job, statuses, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if job.status in statuses:
                return
            time.sleep(0.02)
        self.fail(f"job stayed {job.status} ({job.stage}, error={job.error})")

    # --- tests
    def test_review_pause_edit_and_approve(self):
        job = self.make_job(review=True)
        self.wait_for(job, {"awaiting_review"})
        self.assertEqual(self.tts.calls, [], "no voice is generated before approval")

        self.service.update_segments(job.job_id, [{"id": 1, "translated_text": "  సరిచేసిన   లైన్ "}])
        self.assertEqual(job.segments[1]["translated_text"], "సరిచేసిన లైన్")
        self.assertTrue(job.segments[1]["edited"])
        self.assertEqual(job.segments[1]["machine_translated_text"], "తెలుగు 1")

        self.service.approve(job.job_id)
        self.wait_for(job, {"completed"})
        self.assertIn("సరిచేసిన లైన్", self.tts.calls)
        self.assertTrue(job.output_path.is_file())
        # Per-line audio survives cleanup so single lines can be regenerated later.
        for i in range(3):
            self.assertTrue((job.directory / f"segment-{i:04d}.wav").is_file())
        self.assertFalse(list(job.directory.glob("*attempt*")))

    def test_approve_requires_review_state(self):
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        with self.assertRaises(JobStateError):
            self.service.approve(job.job_id)

    def test_regenerate_only_selected_lines(self):
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.tts.calls.clear()
        self.service.update_segments(job.job_id, [{"id": 2, "translated_text": "కొత్త"}])
        self.assertTrue(job.segments[2]["needs_regeneration"])

        self.service.regenerate(job.job_id)
        self.assertIn(job.status, {"queued", "running", "completed"})
        while job.status != "completed" or self.tts.calls == []:
            time.sleep(0.02)
        self.assertEqual(self.tts.calls, ["కొత్త"])
        self.assertNotIn("needs_regeneration", job.segments[2])
        self.assertEqual(len(self.render_calls), 2, "video re-rendered with all lines")
        self.assertEqual(len(self.render_calls[-1]), 3)

    def test_failed_regeneration_keeps_previous_video(self):
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.tts.fail_on = "బ్రోకెన్"
        self.service.update_segments(job.job_id, [{"id": 0, "translated_text": "బ్రోకెన్"}])
        self.service.regenerate(job.job_id, [0])
        deadline = time.time() + 10
        while time.time() < deadline and not any("Regeneration failed" in w for w in job.warnings):
            time.sleep(0.02)
        self.assertEqual(job.status, "completed")
        self.assertTrue(job.output_path.is_file())
        self.assertTrue(job.segments[0]["needs_regeneration"])

    def test_cancel_running_job_stops_at_next_line(self):
        gate = threading.Event()
        self.tts.gate = gate
        job = self.make_job(review=False)
        self.wait_for(job, {"running"})
        while not job.stage.startswith("Generating"):
            time.sleep(0.01)
        self.service.cancel(job.job_id)
        gate.set()
        self.wait_for(job, {"cancelled"})
        self.assertLess(len(self.tts.calls), 3)

    def test_cancel_awaiting_review(self):
        job = self.make_job(review=True)
        self.wait_for(job, {"awaiting_review"})
        self.service.cancel(job.job_id)
        self.assertEqual(job.status, "cancelled")
        with self.assertRaises(JobStateError):
            self.service.cancel(job.job_id)

    def test_runtime_limit_stops_job(self):
        self.service.settings = self.settings.model_copy(update={"job_max_runtime_seconds": 1})
        gate = threading.Event()
        self.tts.gate = gate
        job = self.make_job(review=False)
        self.wait_for(job, {"running"})
        time.sleep(1.2)
        gate.set()
        self.wait_for(job, {"failed"})
        self.assertIn("time limit", job.error)

    def test_edits_are_validated(self):
        job = self.make_job(review=True)
        self.wait_for(job, {"awaiting_review"})
        with self.assertRaises(JobStateError) as missing:
            self.service.update_segments(job.job_id, [{"id": 99, "translated_text": "x"}])
        self.assertEqual(missing.exception.status_code, 404)
        with self.assertRaises(JobStateError):
            self.service.update_segments(job.job_id, [{"id": 0, "translated_text": "   "}])
        with self.assertRaises(JobStateError):
            self.service.update_segments(job.job_id, [{"id": 0, "speaker_id": "speaker-9"}])

    def test_saved_voice_override_is_used(self):
        job = self.make_job(review=True)
        self.wait_for(job, {"awaiting_review"})
        source = job.directory / "references" / "speaker-1.wav"
        voice = self.service.voice_library.save("Narrator", source, "saved transcript", {})
        self.service.set_voice_overrides(job.job_id, {"speaker-1": voice["voice_id"]})
        references = self.service._references(job)
        self.assertEqual(references["speaker-1"][1], "saved transcript")
        with self.assertRaises(JobStateError):
            self.service.set_voice_overrides(job.job_id, {"speaker-1": "0" * 32})

    def test_history_lists_newest_first_and_delete(self):
        first = self.make_job(review=True)
        self.wait_for(first, {"awaiting_review"})
        second = self.make_job(review=True)
        self.wait_for(second, {"awaiting_review"})
        self.assertEqual([j.job_id for j in self.service.list_jobs()][:2], [second.job_id, first.job_id])
        self.service.cancel(first.job_id)
        self.service.delete(first.job_id)
        self.assertIsNone(self.service.get(first.job_id))
        self.assertFalse(first.directory.exists())

    def test_awaiting_review_survives_restart(self):
        job = self.make_job(review=True)
        self.wait_for(job, {"awaiting_review"})
        restarted = DubbingJobService(self.settings)
        try:
            again = restarted.get(job.job_id)
            self.assertEqual(again.status, "awaiting_review")
            self.assertEqual(again.context["references"]["speaker-1"]["transcript"], "hello there")
            self.assertEqual(again.video_name, "clip.mp4")
        finally:
            restarted.executor.shutdown()

    # --- several takes per line, clearest kept
    def test_retakes_until_a_take_passes_the_speech_check(self):
        self.checker.scores = [0.1, 0.9]  # line 0: babble, then clear; other lines pass first time
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.assertEqual(len(self.tts.calls), 4)
        first = job.segments[0]["timing_attempts"][0]
        self.assertEqual([t["score"] for t in first["takes"]], [0.1, 0.9])
        self.assertEqual(first["speech_check_score"], 0.9)
        self.assertFalse(any("may sound unclear" in w for w in job.warnings))
        self.assertFalse(list(job.directory.glob("*take*")))

    def test_keeps_best_take_and_warns_when_none_pass(self):
        self.checker.scores = [0.3, 0.5, 0.2]
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        first = job.segments[0]["timing_attempts"][0]
        self.assertEqual(len(first["takes"]), 3)
        self.assertEqual(first["speech_check_score"], 0.5)
        self.assertTrue(any(w.startswith("Line 1 may sound unclear") for w in job.warnings))

    def test_unavailable_check_keeps_first_take(self):
        self.checker.scores = [None, None, None]
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.assertEqual(len(self.tts.calls), 3)
        self.assertFalse(any("may sound unclear" in w for w in job.warnings))

    def test_single_take_setting_skips_the_check(self):
        self.settings.tts_takes_per_line = 1
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.assertEqual(len(self.tts.calls), 3)
        self.assertEqual(self.checker.calls, [])

    # --- voice engines
    def test_new_jobs_use_the_native_voice_by_default(self):
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.assertEqual(job.context["voice_engine"], "native")
        self.assertEqual(self.tts.engines, ["native"] * 3)
        request = self.tts.native_requests[0]
        self.assertEqual(request["voices"]["male"], "te-IN-MohanNeural")
        self.assertEqual(request["gender"], "auto")
        attempt = job.segments[0]["timing_attempts"][0]
        self.assertEqual(attempt["engine"], "native")
        self.assertEqual(attempt["native_voice"], "te-IN-MohanNeural")
        self.assertEqual(job.speaker_registry[0]["base_voice_used"], "male")

    def test_indicf5_engine_can_be_chosen_per_job(self):
        job = self.make_job(review=False, voice_engine="indicf5")
        self.wait_for(job, {"completed"})
        self.assertEqual(self.tts.engines, ["indicf5"] * 3)

    def test_native_failure_falls_back_to_indicf5_once(self):
        self.tts.native_error = "no internet"
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.assertEqual(self.tts.native_attempts, 1, "later lines skip the unreachable voice")
        self.assertEqual(self.tts.engines, ["indicf5"] * 3)
        self.assertEqual(sum("native Telugu voice was unavailable" in w for w in job.warnings), 1)

    def test_base_voice_choice_marks_lines_and_is_used(self):
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        self.service.set_base_voices(job.job_id, {"speaker-1": "female"})
        self.assertTrue(all(s.get("needs_regeneration") for s in job.segments))
        with self.assertRaises(JobStateError):
            self.service.set_base_voices(job.job_id, {"speaker-1": "robot"})
        with self.assertRaises(JobStateError):
            self.service.set_base_voices(job.job_id, {"speaker-9": "male"})
        self.tts.native_requests.clear()
        self.service.regenerate(job.job_id)
        while job.status != "completed" or len(self.tts.native_requests) < 3:
            time.sleep(0.02)
        self.assertEqual({r["gender"] for r in self.tts.native_requests}, {"female"})

    def test_jobs_from_before_engines_keep_indicf5(self):
        job = self.make_job(review=False)
        self.wait_for(job, {"completed"})
        job.context.pop("voice_engine")
        self.assertEqual(self.service._voice_engine(job), "indicf5")


if __name__ == "__main__":
    unittest.main()
