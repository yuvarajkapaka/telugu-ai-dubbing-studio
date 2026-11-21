"""SRT and WebVTT export of a job's dialogue."""
from __future__ import annotations

from typing import Any

MIN_CUE_SECONDS = 0.5


def _timestamp(seconds: float, separator: str) -> str:
    millis = max(0, round(seconds * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"


def build_cues(segments: list[dict[str, Any]], track: str) -> list[tuple[float, float, str]]:
    """(start, end, text) per line. The dubbed track follows the generated speech length."""
    field = "translated_text" if track == "dubbed" else "original_text"
    ordered = sorted(segments, key=lambda s: float(s.get("start", 0.0)))
    cues: list[tuple[float, float, str]] = []
    for index, segment in enumerate(ordered):
        text = " ".join(str(segment.get(field) or "").split())
        if not text:
            continue
        start = float(segment.get("start", 0.0))
        if track == "dubbed" and segment.get("output_duration"):
            end = start + float(segment["output_duration"])
        else:
            end = float(segment.get("end", start))
        end = max(end, start + MIN_CUE_SECONDS)
        if index + 1 < len(ordered):
            # Cues must not overlap the next line, or players stack them.
            end = min(end, max(start + 0.05, float(ordered[index + 1].get("start", end))))
        cues.append((start, end, text))
    return cues


def to_srt(segments: list[dict[str, Any]], track: str = "dubbed") -> str:
    blocks = [
        f"{number}\n{_timestamp(start, ',')} --> {_timestamp(end, ',')}\n{text}\n"
        for number, (start, end, text) in enumerate(build_cues(segments, track), start=1)
    ]
    return "\n".join(blocks)


def to_vtt(segments: list[dict[str, Any]], track: str = "dubbed") -> str:
    blocks = [
        f"{_timestamp(start, '.')} --> {_timestamp(end, '.')}\n{text}\n"
        for start, end, text in build_cues(segments, track)
    ]
    return "WEBVTT\n\n" + "\n".join(blocks)
