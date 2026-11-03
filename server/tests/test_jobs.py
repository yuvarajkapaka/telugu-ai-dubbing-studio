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
