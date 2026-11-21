"""Saved voices and the user glossary: small file-backed stores shared by all jobs."""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any

from .config import Settings

MAX_GLOSSARY_ENTRIES = 500
MAX_TERM_LENGTH = 120


class LibraryError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


class VoiceLibrary:
    """Speaker references saved from a job so later jobs can reuse the same voice."""

    def __init__(self, settings: Settings) -> None:
        self.root = settings.voice_library_dir
        self._lock = threading.Lock()

    def list(self) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        voices = []
        for marker in self.root.glob("*/voice.json"):
            try:
                voices.append(self._public(json.loads(marker.read_text(encoding="utf-8"))))
            except (OSError, ValueError):
                continue
        return sorted(voices, key=lambda voice: voice.get("created_at", 0), reverse=True)

    def get(self, voice_id: str) -> dict[str, Any] | None:
        if not re.fullmatch(r"[0-9a-f]{32}", voice_id or ""):
            return None
        marker = self.root / voice_id / "voice.json"
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        audio = self.root / voice_id / "reference.wav"
        if not audio.is_file():
            return None
        return {**data, "audio_path": audio}

    def save(self, name: str, audio_path: Path, transcript: str, source: dict[str, Any]) -> dict[str, Any]:
        name = " ".join((name or "").split())
        if not name or len(name) > 60:
            raise LibraryError("Voice name must contain between 1 and 60 characters.")
        if not transcript.strip():
            raise LibraryError("This speaker has no reference transcript to save.")
        if not audio_path.is_file():
            raise LibraryError("This speaker's reference audio is no longer available.", 409)
        try:
            with wave.open(str(audio_path), "rb") as wf:
                seconds = round(wf.getnframes() / max(1, wf.getframerate()), 2)
        except (wave.Error, EOFError, OSError) as exc:
            raise LibraryError("The reference audio is not a readable WAV file.", 409) from exc
        voice_id = uuid.uuid4().hex
        directory = self.root / voice_id
        with self._lock:
            directory.mkdir(parents=True, exist_ok=False)
            shutil.copyfile(audio_path, directory / "reference.wav")
            data = {
                "voice_id": voice_id,
                "name": name,
                "transcript": transcript.strip(),
                "duration_seconds": seconds,
                "created_at": time.time(),
                "source": source,
            }
            _write_json_atomic(directory / "voice.json", data)
        return self._public(data)

    def delete(self, voice_id: str) -> bool:
        if self.get(voice_id) is None:
            return False
        with self._lock:
            shutil.rmtree(self.root / voice_id, ignore_errors=True)
        return True

    @staticmethod
    def _public(data: dict[str, Any]) -> dict[str, Any]:
        return {key: data.get(key) for key in ("voice_id", "name", "transcript", "duration_seconds", "created_at", "source")}


class GlossaryStore:
    """Name and term spellings the translator must use, e.g. "Gekko Dub" -> "గెక్కో డబ్"."""

    def __init__(self, settings: Settings) -> None:
        self.path = settings.glossary_path
        self._lock = threading.Lock()

    def load(self) -> list[dict[str, str]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        entries = data.get("entries") if isinstance(data, dict) else None
        return self._validate(entries or [], strict=False)

    def save(self, entries: list[dict[str, Any]]) -> list[dict[str, str]]:
        cleaned = self._validate(entries, strict=True)
        with self._lock:
            _write_json_atomic(self.path, {"entries": cleaned})
        return cleaned

    def for_language(self, language: str) -> list[dict[str, str]]:
        wanted = (language or "Telugu").strip().lower()
        return [entry for entry in self.load() if entry["language"].lower() == wanted]

    @staticmethod
    def _validate(entries: list[Any], strict: bool) -> list[dict[str, str]]:
        if not isinstance(entries, list):
            raise LibraryError("Glossary entries must be a list.")
        if len(entries) > MAX_GLOSSARY_ENTRIES:
            raise LibraryError(f"The glossary is limited to {MAX_GLOSSARY_ENTRIES} entries.")
        cleaned: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                if strict:
                    raise LibraryError("Each glossary entry must be an object.")
                continue
            source = " ".join(str(entry.get("source", "")).split())
            target = " ".join(str(entry.get("target", "")).split())
            language = " ".join(str(entry.get("language") or "Telugu").split())
            if not source or not target:
                if strict:
                    raise LibraryError("Each glossary entry needs both a source term and its spelling.")
                continue
            if max(len(source), len(target), len(language)) > MAX_TERM_LENGTH:
                raise LibraryError(f"Glossary terms are limited to {MAX_TERM_LENGTH} characters.")
            key = (source.lower(), language.lower())
            if key in seen:
                if strict:
                    raise LibraryError(f'"{source}" appears more than once for {language}.')
                continue
            seen.add(key)
            cleaned.append({"source": source, "target": target, "language": language})
        return cleaned
