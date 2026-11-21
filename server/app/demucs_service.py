from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from threading import Lock

from .config import Settings

logger = logging.getLogger(__name__)


class DemucsError(Exception):
    """A safe, user-facing source-separation failure."""


def _demucs_env(settings: Settings) -> dict[str, str]:
    env = dict(os.environ)
    if settings.demucs_cache_dir:
        env["HF_HOME"] = settings.demucs_cache_dir
    return env


class DemucsWorker:
    """Keeps one Demucs process (and its model) loaded across jobs."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._process: subprocess.Popen[str] | None = None
        self._stderr_file = None
        self._lock = Lock()
        self.device: str | None = None

    def _request(self, payload: dict) -> dict:
        if self._process is None or self._process.poll() is not None:
            log_path = self.settings.job_output_dir / "demucs-worker.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if self._stderr_file is not None:
                self._stderr_file.close()
            self._stderr_file = log_path.open("a", encoding="utf-8")
            self._process = subprocess.Popen(
                [
                    str(self.settings.demucs_python_executable),
                    str(Path(__file__).with_name("demucs_worker.py")),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self._stderr_file,
                text=True,
                encoding="utf-8",
                bufsize=1,
                env=_demucs_env(self.settings),
            )
        assert self._process.stdin is not None and self._process.stdout is not None
        try:
            self._process.stdin.write(json.dumps(payload) + "\n")
            self._process.stdin.flush()
            line = self._process.stdout.readline()
        except OSError as exc:
            self._process = None
            raise DemucsError("The Demucs worker stopped unexpectedly.") from exc
        if not line:
            self._process = None
            raise DemucsError("The Demucs worker stopped unexpectedly; see jobs/demucs-worker.log.")
        response = json.loads(line)
        if not response.get("ok"):
            raise DemucsError(str(response.get("error", "Demucs separation failed.")))
        self.device = response.get("device", self.device)
        return response

    def warm_up(self) -> None:
        with self._lock:
            self._request({"ping": True, "model": self.settings.demucs_model})
        logger.info("Demucs worker ready on %s.", self.device)

    def release(self) -> None:
        """Stop the worker process so its GPU memory goes back to the other stages."""
        with self._lock:
            process, self._process = self._process, None
            if process is not None and process.poll() is None:
                try:
                    process.stdin.close()
                    process.wait(timeout=10)
                except Exception:
                    process.kill()

    def separate(self, audio_path: Path, vocals: Path, accompaniment: Path) -> None:
        with self._lock:
            self._request(
                {
                    "model": self.settings.demucs_model,
                    "audio_path": str(audio_path),
                    "vocals_path": str(vocals),
                    "accompaniment_path": str(accompaniment),
                }
            )


_workers: dict[int, DemucsWorker] = {}


def get_worker(settings: Settings) -> DemucsWorker:
    worker = _workers.get(id(settings))
    if worker is None:
        worker = _workers[id(settings)] = DemucsWorker(settings)
    return worker


def separate_audio(
    audio_path: Path,
    output_directory: Path,
    settings: Settings,
) -> tuple[Path, Path]:
    executable = settings.demucs_python_executable
    if not executable.is_file():
        raise DemucsError(
            "Demucs is unavailable. Install the isolated Demucs environment to preserve "
            "background audio; the original track was muted."
        )

    audio_path = Path(audio_path).resolve()
    output_directory = Path(output_directory).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)

    stem_directory = output_directory / settings.demucs_model / audio_path.stem
    vocals = stem_directory / "vocals.wav"
    accompaniment = stem_directory / "no_vocals.wav"

    # Reuse cached stems if already computed
    if vocals.is_file() and accompaniment.is_file() and vocals.stat().st_size > 0 and accompaniment.stat().st_size > 0:
        return vocals, accompaniment

    try:
        get_worker(settings).separate(audio_path, vocals, accompaniment)
    except (DemucsError, OSError, ValueError) as exc:
        logger.warning("Demucs worker failed (%s); falling back to the CLI.", exc)
        _separate_with_cli(audio_path, output_directory, settings)

    if not vocals.is_file() or not accompaniment.is_file():
        raise DemucsError("Demucs completed without producing both required audio stems.")
    return vocals, accompaniment


def _separate_with_cli(audio_path: Path, output_directory: Path, settings: Settings) -> None:
    command = [
        str(settings.demucs_python_executable),
        "-m",
        "demucs.separate",
        "--two-stems=vocals",
        "-n",
        settings.demucs_model,
        "--out",
        str(output_directory),
        str(audio_path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            cwd=str(output_directory),
            env=_demucs_env(settings),
        )
    except OSError as exc:
        raise DemucsError("The isolated Demucs environment could not be started.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout)[-500:].strip()
        raise DemucsError(
            "Demucs could not separate the source audio."
            + (f" Details: {detail}" if detail else "")
        )
