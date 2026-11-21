import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app


class JobEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_video_extension_is_validated(self):
        response = self.client.post(
            "/api/dubbing/jobs",
            files={"video": ("sample.txt", b"not video", "text/plain")},
        )
        self.assertEqual(response.status_code, 415)

    def test_job_creation_returns_id_and_defaults(self):
        job = SimpleNamespace(
            job_id="job-1",
            status="queued",
            stage="Queued",
            progress=0,
            source_language=None,
            target_language="Telugu",
            segments=[],
            error=None,
            warnings=[],
            output_path=None,
        )
        service = Mock()
        service.create_job.return_value = job
        with patch("app.main.dubbing_job_service", service):
            response = self.client.post(
                "/api/dubbing/jobs",
                files={"video": ("sample.mp4", b"video", "video/mp4")},
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["target_language"], "Telugu")
        self.assertEqual(response.json()["job_id"], "job-1")
        service.create_job.assert_called_once()

    def test_unknown_job_is_rejected(self):
        with patch("app.main.dubbing_job_service.get", return_value=None):
            response = self.client.get("/api/dubbing/jobs/missing")
        self.assertEqual(response.status_code, 404)


class JobPersistenceTests(unittest.TestCase):
    def test_jobs_survive_restart_and_running_jobs_are_marked_failed(self):
        import tempfile
        from pathlib import Path

        from app.config import Settings
        from app.job_service import DubbingJob, DubbingJobService

        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(job_output_dir=Path(directory))
            service = DubbingJobService(settings)
            done_dir = Path(directory) / "done"
            done_dir.mkdir()
            (done_dir / "dubbed-telugu.mp4").write_bytes(b"video")
            done = DubbingJob(job_id="done", directory=done_dir)
            service._update(done, status="completed", progress=100, output_path=done_dir / "dubbed-telugu.mp4")
            busy_dir = Path(directory) / "busy"
            busy_dir.mkdir()
            busy = DubbingJob(job_id="busy", directory=busy_dir)
            service._update(busy, status="running", progress=40)

            restarted = DubbingJobService(settings)

            self.assertEqual(restarted.get("done").status, "completed")
            self.assertEqual(restarted.get("done").output_path, done_dir / "dubbed-telugu.mp4")
            self.assertEqual(restarted.get("busy").status, "failed")
            self.assertIn("restarted", restarted.get("busy").error)
            service.executor.shutdown()
            restarted.executor.shutdown()
