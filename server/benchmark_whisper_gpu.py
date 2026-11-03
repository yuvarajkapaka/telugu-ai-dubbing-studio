"""Benchmark Faster-Whisper transcription on an NVIDIA CUDA device."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe an audio file with Faster-Whisper on CUDA."
    )
    parser.add_argument("audio_path", help="Path to an audio or video file.")
    return parser.parse_args()


def load_model() -> Any:
    try:
        from faster_whisper import WhisperModel
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Faster-Whisper is not installed in the active Python environment."
        ) from exc

    print("Loading Faster-Whisper small model on CUDA with float16...")
    started_at = time.perf_counter()
    try:
        model = WhisperModel("small", device="cuda", compute_type="float16")
    except Exception as exc:
        raise RuntimeError(
            "CUDA/cuDNN initialization failed while loading Faster-Whisper. "
            f"Actual error: {exc}"
        ) from exc

    elapsed = time.perf_counter() - started_at
    print(f"Model loading completed in {elapsed:.3f} seconds.")
    return model


def benchmark(audio_path: Path) -> int:
    try:
        model = load_model()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print("Transcribing on CUDA with beam_size=5...")
    started_at = time.perf_counter()
    try:
        segments, info = model.transcribe(str(audio_path), beam_size=5)
        timestamped_segments = []
        for segment in segments:
            timestamped_segments.append(segment)
    except Exception as exc:
        print(f"GPU transcription failed. Actual error: {exc}", file=sys.stderr)
        return 1

    elapsed = time.perf_counter() - started_at
    print(f"Detected language: {info.language}")
    print(f"Language probability: {info.language_probability:.4f}")
    if info.duration:
        print(f"Audio duration: {info.duration:.3f} seconds")
    print("Timestamped dialogue:")
    for segment in timestamped_segments:
        print(f"[{segment.start:.2f}s - {segment.end:.2f}s] {segment.text.strip()}")

    print(
        "GPU transcription completed successfully "
        f"({len(timestamped_segments)} segments) in {elapsed:.3f} seconds."
    )
    return 0


def main() -> int:
    args = parse_args()
    audio_path = Path(args.audio_path).expanduser()
    if not audio_path.is_file():
        print(f"Audio file not found: {audio_path}", file=sys.stderr)
        return 1
    return benchmark(audio_path)


if __name__ == "__main__":
    raise SystemExit(main())
