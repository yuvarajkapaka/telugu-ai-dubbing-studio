from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np


class MediaProcessingError(Exception):
    pass


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise MediaProcessingError("FFmpeg is not installed or is not available on PATH.") from exc
    if result.returncode:
        raise MediaProcessingError(result.stderr[-1000:] or "FFmpeg processing failed.")
    return result


def extract_audio(video_path: Path, audio_path: Path) -> None:
    audio_path = Path(audio_path).resolve()
    video_path = Path(video_path).resolve()
    # Reuse cached extraction if audio already exists and is newer than video
    if audio_path.is_file() and audio_path.stat().st_size > 0 and audio_path.stat().st_mtime >= video_path.stat().st_mtime:
        return
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    _run([
        "ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "24000",
        "-c:a", "pcm_s16le", str(audio_path),
    ])


def probe_duration(media_path: Path) -> float:
    media_path = Path(media_path).resolve()
    if media_path.suffix.lower() == ".wav" and media_path.is_file():
        try:
            with wave.open(str(media_path), "rb") as wf:
                framerate = wf.getframerate()
                if framerate > 0:
                    return round(wf.getnframes() / framerate, 3)
                return 0.0
        except (wave.Error, EOFError, OSError):
            pass

    try:
        result = _run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "json", str(media_path),
        ])
        data = json.loads(result.stdout)
        dur = data.get("format", {}).get("duration")
        if dur is None or dur == "N/A":
            return 0.0
        return float(dur)
    except (MediaProcessingError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return 0.0


def extract_segment(audio_path: Path, output_path: Path, start: float, end: float) -> None:
    _run([
        "ffmpeg", "-y", "-ss", f"{max(0, start):.3f}", "-to", f"{max(start, end):.3f}",
        "-i", str(audio_path), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
        str(output_path),
    ])


def fit_audio_to_window(
    audio_path: Path,
    output_path: Path,
    available_seconds: float,
    max_speed: float = 1.25,
) -> tuple[float, bool]:
    """Speed up a generated clip modestly without dropping its tail."""
    duration = probe_duration(audio_path)
    if available_seconds <= 0 or duration <= available_seconds:
        return duration, False
    speed = min(max_speed, duration / available_seconds)
    filters = _atempo_filters(speed)
    _run([
        "ffmpeg", "-y", "-i", str(audio_path),
        "-filter:a", ",".join(filters),
        "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
        str(output_path),
    ])
    return probe_duration(output_path), True


def _atempo_filters(speed: float) -> list[str]:
    filters: list[str] = []
    remaining = speed
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    filters.append(f"atempo={remaining:.6f}")
    return filters


def mix_tracks(first: Path, second: Path, output_path: Path) -> None:
    """Sum two audio files at unity gain (no amix normalisation)."""
    _run([
        "ffmpeg", "-y", "-i", str(first), "-i", str(second),
        "-filter_complex", "amix=inputs=2:duration=longest:normalize=0",
        "-c:a", "pcm_s16le", str(output_path),
    ])


def extract_mono_16k(media_path: Path, output_path: Path) -> None:
    """16 kHz mono WAV, the input format Wav2Lip's audio encoder expects."""
    _run(["ffmpeg", "-y", "-i", str(media_path), "-vn", "-ac", "1", "-ar", "16000", str(output_path)])


def assemble_dialogue_track(segment_audio_paths: list[tuple[Path, float]], output_path: Path) -> bool:
    """Place every line on one timeline in a single WAV.

    Passing hundreds of clips as separate FFmpeg inputs overflows the Windows
    command line on long videos. Returns False (caller falls back to per-clip
    inputs) when the clips are not all PCM16 mono at one sample rate.
    """
    clips: list[tuple[np.ndarray, int]] = []
    rate: int | None = None
    try:
        for path, start in segment_audio_paths:
            with wave.open(str(path), "rb") as wf:
                if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                    return False
                if rate is None:
                    rate = wf.getframerate()
                elif wf.getframerate() != rate:
                    return False
                samples = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
            clips.append((samples.astype(np.float32), max(0, round(start * rate))))
    except (wave.Error, EOFError, OSError):
        return False
    if rate is None:
        return False
    length = max((offset + len(samples) for samples, offset in clips), default=0)
    track = np.zeros(length, dtype=np.float32)
    for samples, offset in clips:
        track[offset:offset + len(samples)] += samples
    pcm = np.clip(track, -32768, 32767).astype(np.int16)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())
    return True


def render_dubbed_video(
    video_path: Path,
    segment_audio_paths: list[tuple[Path, float]],
    output_path: Path,
    original_audio_level: float,
    accompaniment_path: Path | None = None,
) -> None:
    if not segment_audio_paths:
        raise MediaProcessingError("No generated dialogue audio was available.")
    if len(segment_audio_paths) > 1:
        dialogue_track = Path(output_path).with_name(Path(output_path).stem + "-dialogue.wav")
        if assemble_dialogue_track(segment_audio_paths, dialogue_track):
            segment_audio_paths = [(dialogue_track, 0.0)]
    command = ["ffmpeg", "-y", "-i", str(video_path)]
    if accompaniment_path is not None:
        command.extend(["-i", str(accompaniment_path)])
    for path, _ in segment_audio_paths:
        command.extend(["-i", str(path)])
    filters: list[str] = []
    delayed_labels: list[str] = []
    dialogue_input_start = 2 if accompaniment_path is not None else 1
    for index, (_, start) in enumerate(segment_audio_paths, start=dialogue_input_start):
        label = f"d{index}"
        delay = max(0, round(start * 1000))
        filters.append(f"[{index}:a]adelay={delay}|{delay},volume=1[{label}]")
        delayed_labels.append(f"[{label}]")
    mix_label = "dubmix"
    filters.append(
        f"{''.join(delayed_labels)}amix=inputs={len(delayed_labels)}:duration=longest:"
        f"normalize=0[{mix_label}]"
    )
    # The uploaded source track is never mixed directly; only a validated
    # accompaniment stem may be added below the generated dialogue.
    filters.append(f"[{mix_label}]anull[aout]")
    if accompaniment_path is not None:
        filters.append(
            f"[1:a]volume={max(0, min(1, original_audio_level)):.3f}[bg];"
            f"[aout][bg]amix=inputs=2:duration=longest:normalize=0[finalaudio]"
        )
        audio_label = "[finalaudio]"
    else:
        audio_label = "[aout]"
    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", audio_label, "-c:v", "copy", "-c:a", "aac",
        "-b:a", "192k", "-movflags", "+faststart", str(output_path),
    ])
    _run(command)
