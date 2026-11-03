"""Standalone CPU transcription check using Faster-Whisper."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe an audio file with Faster-Whisper (CPU/int8)."
    )
    parser.add_argument(
        "audio_path",
        nargs="?",
        help="Path to an audio or video file to transcribe.",
    )
    return parser.parse_args()


def load_model() -> Any:
    try:
        from faster_whisper import WhisperModel
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Faster-Whisper is not installed in this Python environment. "
            "Install it with: python -m pip install faster-whisper"
        ) from exc

    try:
        return WhisperModel("small", device="cpu", compute_type="int8")
    except Exception as exc:
        raise RuntimeError(
            "Could not load the Faster-Whisper small model. "
            "The model may need to be downloaded or the download may have failed."
        ) from exc


def transcribe(audio_path: Path) -> int:
    model = load_model()

    try:
        segments, info = model.transcribe(str(audio_path), beam_size=5)
        print(f"Detected language: {info.language}")
        print(f"Language probability: {info.language_probability:.4f}")
        print("Timestamped dialogue:")

        segment_count = 0
        for segment in segments:
            print(f"[{segment.start:.2f}s - {segment.end:.2f}s] {segment.text.strip()}")
            segment_count += 1
    except Exception as exc:
        print(f"Transcription failed: {exc}", file=sys.stderr)
        return 1

    print(f"Transcription completed successfully ({segment_count} segments).")
    return 0


def main() -> int:
    args = parse_args()
    if not args.audio_path:
        print("No audio file was provided.")
        print("Usage: python test_whisper.py <path-to-audio-file>")
        return 0

    audio_path = Path(args.audio_path).expanduser()
    if not audio_path.is_file():
        print(f"Audio file not found: {audio_path}", file=sys.stderr)
        return 1

    return transcribe(audio_path)


if __name__ == "__main__":
    raise SystemExit(main())
