"""Chunked translation, glossary, subtitles, dialogue-track assembly and the new API surface."""
import asyncio
import json
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import numpy as np
from fastapi.testclient import TestClient

from app.config import Settings
from app.library_service import GlossaryStore, LibraryError, VoiceLibrary
from app.llm_service import LLMTranslationService
from app.media_service import assemble_dialogue_track
from app.subtitles import to_srt, to_vtt


def write_pcm(path: Path, samples: np.ndarray, rate: int = 24_000) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(samples.astype(np.int16).tobytes())


class ChunkedTranslationTests(unittest.TestCase):
    def test_long_scripts_are_split_with_read_only_context(self):
        settings = Settings(llm_chunk_size=2, llm_chunk_context_lines=1)
        service = LLMTranslationService(settings)
        requests: list[dict] = []

        async def complete(system, user, json_mode=False, temperature=None):
            body = json.loads(user)
            requests.append({"system": system, **body})
            # Also "translate" a context line, which must be ignored.
            ids = [s["id"] for s in body["segments"]] + [999]
            return json.dumps({"translations": [{"id": i, "translated_text": f"t{i}"} for i in ids]})

        service.complete = complete
        segments = [{"id": i, "text": f"line {i}"} for i in range(5)]
        result = asyncio.run(service.translate_batch(segments, "Hindi"))

        self.assertEqual([r["translated_text"] for r in result], ["t0", "t1", "t2", "t3", "t4"])
        self.assertEqual([[s["id"] for s in r["segments"]] for r in requests], [[0, 1], [2, 3], [4]])
        self.assertNotIn("context_before", requests[0])
        self.assertEqual(requests[0]["context_after"], [{"speaker_id": "speaker-1", "text": "line 2"}])
        self.assertEqual(requests[1]["context_before"][0]["text"], "line 1")
        self.assertIn("do NOT translate", requests[1]["system"])

    def test_user_glossary_is_sent_and_enforced(self):
        service = LLMTranslationService(
            Settings(), user_glossary=[{"source": "Gekko Dub", "target": "గెక్కో డబ్"}]
        )
        seen: list[dict] = []

        async def complete(system, user, json_mode=False, temperature=None):
            seen.append(json.loads(user))
            return json.dumps({"translations": [{"id": 0, "translated_text": "జెక్కో డబ్ తో చూడండి"}]})

        service.complete = complete
        result = asyncio.run(service.translate_batch([{"id": 0, "text": "Watch with Gekko Dub"}], "Telugu"))
        self.assertEqual(seen[0]["name_spellings"], [{"name": "Gekko Dub", "spelling": "గెక్కో డబ్"}])
        self.assertEqual(result[0]["translated_text"], "గెక్కో డబ్ తో చూడండి")

    def test_user_spelling_beats_model_glossary(self):
        service = LLMTranslationService(Settings(), user_glossary=[{"source": "Gekko", "target": "గెక్కో"}])
        service.glossary = [{"variants": ["Gekko"], "telugu": "జెక్కో"}, {"variants": ["Ravi"], "telugu": "రవి"}]
        self.assertEqual([t["telugu"] for t in service._all_terms()], ["గెక్కో", "రవి"])


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = Settings(voice_library_dir=root / "voices", glossary_path=root / "g.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_glossary_round_trip_and_validation(self):
        store = GlossaryStore(self.settings)
        saved = store.save([{"source": " Gekko  Dub ", "target": "గెక్కో డబ్"}, {"source": "Ravi", "target": "रवि", "language": "Hindi"}])
        self.assertEqual(saved[0], {"source": "Gekko Dub", "target": "గెక్కో డబ్", "language": "Telugu"})
        self.assertEqual(store.for_language("telugu"), [saved[0]])
        with self.assertRaises(LibraryError):
            store.save([{"source": "A", "target": "x"}, {"source": "a", "target": "y"}])
        with self.assertRaises(LibraryError):
            store.save([{"source": "A", "target": ""}])

    def test_voice_save_list_delete(self):
        library = VoiceLibrary(self.settings)
        clip = Path(self.tmp.name) / "ref.wav"
        write_pcm(clip, np.zeros(24_000))
        voice = library.save("Narrator", clip, "hello", {"job_id": "j"})
        self.assertEqual(voice["duration_seconds"], 1.0)
        self.assertEqual([v["voice_id"] for v in library.list()], [voice["voice_id"]])
        self.assertTrue(library.get(voice["voice_id"])["audio_path"].is_file())
        self.assertIsNone(library.get("../../etc"))
        self.assertTrue(library.delete(voice["voice_id"]))
        self.assertEqual(library.list(), [])


class SubtitleTests(unittest.TestCase):
    segments = [
        {"start": 0.0, "end": 2.0, "output_duration": 3.5, "original_text": "Hi", "translated_text": "నమస్తే"},
        {"start": 3.0, "end": 4.2, "original_text": "Bye", "translated_text": "బై"},
    ]

    def test_srt_uses_dubbed_length_without_overlap(self):
        srt = to_srt(self.segments)
        self.assertIn("1\n00:00:00,000 --> 00:00:03,000\nనమస్తే", srt)
        self.assertIn("2\n00:00:03,000 --> 00:00:04,200\nబై", srt)

    def test_vtt_source_track(self):
        vtt = to_vtt(self.segments, "source")
        self.assertTrue(vtt.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:00.000 --> 00:00:02.000\nHi", vtt)


class DialogueTrackTests(unittest.TestCase):
    def test_clips_are_placed_at_their_offsets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / "a.wav", root / "b.wav"
            write_pcm(a, np.full(100, 1000), rate=1000)
            write_pcm(b, np.full(100, 2000), rate=1000)
            out = root / "track.wav"
            self.assertTrue(assemble_dialogue_track([(a, 0.0), (b, 0.05)], out))
            with wave.open(str(out)) as wf:
                data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
            self.assertEqual(len(data), 150)
            self.assertEqual(int(data[10]), 1000)
            self.assertEqual(int(data[60]), 3000)  # overlap is summed
            self.assertEqual(int(data[120]), 2000)

    def test_mismatched_rates_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_pcm(root / "a.wav", np.zeros(10), rate=1000)
            write_pcm(root / "b.wav", np.zeros(10), rate=2000)
            self.assertFalse(assemble_dialogue_track([(root / "a.wav", 0), (root / "b.wav", 0)], root / "t.wav"))


def completed_job(**extra):
    values = dict(
        job_id="job-1", status="completed", stage="Completed", progress=100, source_language="en",
        target_language="Telugu", error=None, warnings=[], version=3, voice_overrides={},
        segments=[{"id": 0, "start": 0.0, "end": 1.0, "original_text": "Hi", "translated_text": "హాయ్"}],
        speaker_registry=[{"speaker_id": "speaker-1", "reference_audio_path": "C:/secret/path.wav"}],
    )
    values.update(extra)
    return SimpleNamespace(**values)


class ApiTests(unittest.TestCase):
    def setUp(self):
        from app.main import app, rate_limiter

        rate_limiter._hits.clear()
        self.client = TestClient(app)

    def test_api_key_required_when_configured(self):
        from app.main import settings

        with patch.object(settings, "api_keys", "secret-1,secret-2"):
            self.assertEqual(self.client.get("/api/dubbing/jobs").status_code, 401)
            self.assertEqual(self.client.get("/api/dubbing/jobs", headers={"X-API-Key": "nope"}).status_code, 401)
            self.assertEqual(self.client.get("/api/dubbing/jobs", headers={"X-API-Key": "secret-2"}).status_code, 200)
            self.assertEqual(self.client.get("/api/dubbing/jobs?api_key=secret-1").status_code, 200)
            self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_rate_limit_returns_429(self):
        from app.main import settings

        with patch.object(settings, "rate_limit_per_minute", 2):
            codes = [self.client.get("/api/languages").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_unsupported_target_language(self):
        response = self.client.post(
            "/api/dubbing/jobs",
            files={"video": ("a.mp4", b"v", "video/mp4")},
            data={"target_language": "Klingon"},
        )
        self.assertEqual(response.status_code, 422)

    def test_job_response_hides_server_paths_and_versions_download(self):
        with patch("app.main.dubbing_job_service.get", return_value=completed_job()):
            body = self.client.get("/api/dubbing/jobs/job-1").json()
        self.assertNotIn("reference_audio_path", body["speaker_registry"][0])
        self.assertEqual(body["download_url"], "/api/dubbing/jobs/job-1/download?v=3")

    def test_event_stream_sends_settled_job_and_closes(self):
        with patch("app.main.dubbing_job_service.get", return_value=completed_job()):
            response = self.client.get("/api/dubbing/jobs/job-1/events")
        self.assertEqual(response.status_code, 200)
        events = [line for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertEqual(len(events), 1)
        self.assertEqual(json.loads(events[0][6:])["status"], "completed")

    def test_subtitles_endpoint(self):
        with patch("app.main.dubbing_job_service.get", return_value=completed_job()):
            response = self.client.get("/api/dubbing/jobs/job-1/subtitles?format=srt")
            bad = self.client.get("/api/dubbing/jobs/job-1/subtitles?format=doc")
        self.assertEqual(response.status_code, 200)
        self.assertIn("హాయ్", response.text)
        self.assertIn('filename="telugu-subtitles.srt"', response.headers["content-disposition"])
        self.assertEqual(bad.status_code, 422)

    def test_state_errors_map_to_http(self):
        from app.job_service import JobStateError

        with patch("app.main.dubbing_job_service.approve", side_effect=JobStateError("nope", 409)):
            response = self.client.post("/api/dubbing/jobs/job-1/approve")
        self.assertEqual((response.status_code, response.json()["detail"]), (409, "nope"))

    def test_health_reports_checks(self):
        body = self.client.get("/api/health").json()
        self.assertIn(body["status"], {"healthy", "degraded"})
        for key in ("ffmpeg", "llm_configured", "cuda_devices", "jobs_queued", "auth_enabled"):
            self.assertIn(key, body["checks"])

    def test_languages_include_upload_limit(self):
        body = self.client.get("/api/languages").json()
        self.assertIn("Telugu", body["target_languages"])
        self.assertGreater(body["max_upload_bytes"], 0)

    def test_glossary_endpoint_validates(self):
        response = self.client.put("/api/glossary", json={"entries": [{"source": "", "target": "x"}]})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
