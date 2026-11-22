from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

MIN_SAFE_SLOT_S = 0.5
DIFF_SPEAKER_BUFFER_S = 0.25
SAME_SPEAKER_MAX_BORROW_S = 1.2
DIFF_SPEAKER_MAX_BORROW_S = 0.8
LONG_GAP_THRESHOLD_S = 3.0
LONG_GAP_MAX_BORROW_S = 1.0
MAX_TOTAL_SPEEDUP = 1.35


def estimate_telugu_duration(text: str) -> float:
    """Estimate natural spoken duration in seconds for Telugu/mixed dialogue.

    Spoken Telugu natural rate is ~4.0 syllables/second (~2.0 words/second).
    Includes a 150ms onset/coda margin.
    """
    cleaned = text.strip()
    if not cleaned:
        return 0.5
    words = cleaned.split()
    syllables = 0
    for w in words:
        w_syllables = 0
        has_indic = any("\u0c00" <= ch <= "\u0c7f" for ch in w)
        if has_indic:
            for ch in w:
                if "\u0c05" <= ch <= "\u0c14" or "\u0c3e" <= ch <= "\u0c4c" or ch == "\u0c02":
                    w_syllables += 1
            if w_syllables == 0:
                consonants = sum(1 for ch in w if "\u0c15" <= ch <= "\u0c39")
                w_syllables = max(1, consonants)
        else:
            vowels = "aeiouyAEIOUY"
            in_vowel = False
            for ch in w:
                if ch in vowels:
                    if not in_vowel:
                        w_syllables += 1
                        in_vowel = True
                else:
                    in_vowel = False
            w_syllables = max(1, w_syllables)
        syllables += max(1, w_syllables)

    return max(0.5, round((syllables / 4.0) + 0.15, 3))


def compute_speech_budget(duration_s: float | None) -> dict[str, int]:
    """Calculate a calibrated spoken Telugu speech budget (words and syllables) from duration.
    
    Calibrated for natural spoken Telugu dialogue (~3.8 syllables/sec target, ~4.2 max).
    For slots below 1.5s, accounts for fixed acoustic onset/offset overhead (~150ms).
    """
    if duration_s is None or duration_s <= 0:
        return {"target_words": 1, "max_words": 2, "target_syllables": 2, "max_syllables": 4}
    dur = float(duration_s)
    usable_slot = max(0.2, dur - 0.15) if dur < 1.5 else dur
    return {
        "target_words": max(1, round(usable_slot * 1.7)),
        "max_words": max(1, round(usable_slot * 2.1)),
        "target_syllables": max(2, round(usable_slot * 3.6)),
        "max_syllables": max(2, round(usable_slot * 4.2)),
    }


def get_timing_guidance(duration_s: float | None) -> str:
    """Return qualitative timing adaptation guidance based on original segment duration."""
    if duration_s is None or duration_s <= 0:
        return "Keep the Telugu dialogue concise and natural."
    dur = float(duration_s)
    budget = compute_speech_budget(dur)
    if dur < 1.5:
        return (
            f"Very short spoken line ({dur:.1f}s). Prefer a compact natural Telugu expression "
            f"(target ~{budget['target_words']} words, max {budget['max_words']} words)."
        )
    if dur < 3.5:
        return (
            f"Short spoken line ({dur:.1f}s). Keep Telugu concise while preserving meaning "
            f"(target ~{budget['target_words']} words, max {budget['max_words']} words; ~{budget['target_syllables']} syllables)."
        )
    if dur <= 6.0:
        return (
            f"Normal spoken dialogue ({dur:.1f}s). Prioritize natural conversational Telugu "
            f"(target ~{budget['target_words']} words, max {budget['max_words']} words; ~{budget['target_syllables']} syllables)."
        )
    return (
        f"Longer dialogue ({dur:.1f}s). Preserve nuance and conversational flow "
        f"(target ~{budget['target_words']} words, max {budget['max_words']} words)."
    )


def compute_effective_slot(
    segments: list[dict[str, Any]],
    index: int,
    total_duration_s: float | None = None,
) -> float:
    """Deterministically compute the maximum safe dialogue slot for a segment.
    
    Reused from legacy studio timing engine:
    - Own segment duration: max(MIN_SAFE_SLOT_S, end - start)
    - If trailing segment: borrow from trailing silence
    - Same-speaker next segment: borrow <= 70% of gap, capped at 1.2s (or 0.8s if gap > 3.0s)
    - Different-speaker next segment: preserve >= 250ms buffer before next speaker,
      borrow <= 50% of gap, capped at 0.8s (or 1.0s if gap > 3.0s)
    - Audio never crosses another segment's start time
    - Never returns zero or negative duration
    """
    if not segments or index < 0 or index >= len(segments):
        return MIN_SAFE_SLOT_S

    seg = segments[index]
    try:
        start = float(seg.get("start", 0.0))
        end = float(seg.get("end", start))
    except (ValueError, TypeError):
        start = 0.0
        end = 0.0

    raw_own = max(0.0, end - start)
    own_duration = max(MIN_SAFE_SLOT_S, raw_own)

    # Trailing segment on timeline (no next segment)
    if index + 1 >= len(segments):
        if total_duration_s is not None:
            try:
                tot = float(total_duration_s)
            except (ValueError, TypeError):
                tot = end
            gap = max(0.0, tot - end)
            if gap > LONG_GAP_THRESHOLD_S:
                borrow = min(gap * 0.5, LONG_GAP_MAX_BORROW_S)
            else:
                borrow = min(gap * 0.7, SAME_SPEAKER_MAX_BORROW_S)
            return round(own_duration + max(0.0, borrow), 3)
        return round(own_duration, 3)

    next_seg = segments[index + 1]
    try:
        next_start = float(next_seg.get("start", end))
    except (ValueError, TypeError):
        next_start = end

    gap = next_start - end
    if gap <= 0.0:
        return round(own_duration, 3)

    spk_cur = str(seg.get("speaker_id") or "")
    spk_next = str(next_seg.get("speaker_id") or "")
    same_speaker = bool(spk_cur and spk_next and spk_cur == spk_next)

    if same_speaker:
        if gap > LONG_GAP_THRESHOLD_S:
            borrow = min(gap * 0.5, LONG_GAP_MAX_BORROW_S)
        else:
            borrow = min(gap * 0.7, SAME_SPEAKER_MAX_BORROW_S)
    else:
        # Different speaker: must preserve safety buffer before next speaker starts
        usable_gap = max(0.0, gap - DIFF_SPEAKER_BUFFER_S)
        if gap > LONG_GAP_THRESHOLD_S:
            borrow = min(usable_gap * 0.5, LONG_GAP_MAX_BORROW_S)
        else:
            borrow = min(usable_gap * 0.5, DIFF_SPEAKER_MAX_BORROW_S)

    effective = own_duration + max(0.0, borrow)
    max_legal = max(MIN_SAFE_SLOT_S, next_start - start)
    return round(min(effective, max_legal), 3)


def calculate_sync_plan(
    generated_duration_s: float,
    target_duration_s: float,
    max_speedup: float = MAX_TOTAL_SPEEDUP,
) -> dict[str, Any]:
    """Calculate coordinated speedup factor bounded by max_speedup (default 1.35x)."""
    gen_dur = max(MIN_SAFE_SLOT_S, float(generated_duration_s))
    tgt_dur = max(MIN_SAFE_SLOT_S, float(target_duration_s))

    if gen_dur <= tgt_dur * 1.02:
        return {
            "target_duration_s": round(tgt_dur, 3),
            "generated_duration_s": round(gen_dur, 3),
            "atempo": 1.0,
            "final_duration_s": round(gen_dur, 3),
            "overflow": False,
        }

    desired_speedup = gen_dur / tgt_dur
    atempo = min(max_speedup, round(desired_speedup, 4))
    final_dur = round(gen_dur / atempo, 3)
    overflow = final_dur > (tgt_dur * 1.02)

    return {
        "target_duration_s": round(tgt_dur, 3),
        "generated_duration_s": round(gen_dur, 3),
        "atempo": atempo,
        "final_duration_s": final_dur,
        "overflow": overflow,
    }


def clamp_to_boundary_pcm(
    wav_path: Path,
    output_path: Path,
    start_s: float,
    allowed_end_s: float,
    fade_ms: int = 40,
) -> tuple[float, bool]:
    """Ensure segment audio never crosses allowed_end_s.
    
    If audio duration exceeds (allowed_end_s - start_s), trims and applies
    a smooth PCM fade-out at the tail to prevent clicking or cross-speaker collision.
    """
    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw_frames = wf.readframes(n_frames)

    duration_s = n_frames / framerate if framerate > 0 else 0.0
    max_allowed_dur = max(0.2, allowed_end_s - start_s)

    if duration_s <= max_allowed_dur + 0.02:
        if wav_path != output_path:
            shutil.copyfile(wav_path, output_path)
        return duration_s, False

    # Truncate and fade
    target_frames = int(max_allowed_dur * framerate)
    dtype = np.int16 if sampwidth == 2 else np.int32
    samples = np.frombuffer(raw_frames, dtype=dtype).copy()
    if n_channels > 1:
        samples = samples.reshape(-1, n_channels)
        trimmed = samples[:target_frames, :]
        fade_frames = min(len(trimmed), int((fade_ms / 1000.0) * framerate))
        if fade_frames > 0:
            fade_curve = np.linspace(1.0, 0.0, fade_frames).reshape(-1, 1)
            trimmed[-fade_frames:, :] = (trimmed[-fade_frames:, :] * fade_curve).astype(dtype)
        out_bytes = trimmed.tobytes()
    else:
        trimmed = samples[:target_frames]
        fade_frames = min(len(trimmed), int((fade_ms / 1000.0) * framerate))
        if fade_frames > 0:
            fade_curve = np.linspace(1.0, 0.0, fade_frames)
            trimmed[-fade_frames:] = (trimmed[-fade_frames:] * fade_curve).astype(dtype)
        out_bytes = trimmed.tobytes()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(n_channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(out_bytes)

    new_duration = len(trimmed) / framerate
    return round(new_duration, 3), True


def trim_silence_wav(
    input_path: Path,
    output_path: Path,
    thresh_db: float = -42.0,
) -> float:
    """Trim leading and trailing acoustic silence from a WAV file."""
    with wave.open(str(input_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    dtype = np.int16 if sampwidth == 2 else np.int32
    samples = np.frombuffer(raw, dtype=dtype)
    if len(samples) == 0:
        if input_path != output_path:
            shutil.copyfile(input_path, output_path)
        return 0.0

    if n_channels > 1:
        samples = samples.reshape(-1, n_channels)
        mono = samples.mean(axis=1)
    else:
        mono = samples

    # Calculate frame energy (20ms frames)
    frame_len = max(1, int(0.020 * framerate))
    num_frames = len(mono) // frame_len
    if num_frames == 0:
        if input_path != output_path:
            shutil.copyfile(input_path, output_path)
        return len(mono) / framerate

    framed = mono[:num_frames * frame_len].reshape(num_frames, frame_len)
    rms = np.sqrt(np.mean(framed.astype(np.float32) ** 2, axis=1) + 1e-12)
    max_rms = np.max(rms)
    if max_rms <= 0:
        if input_path != output_path:
            shutil.copyfile(input_path, output_path)
        return len(mono) / framerate

    thresh = max_rms * (10.0 ** (thresh_db / 20.0))
    active_indices = np.where(rms > thresh)[0]
    if len(active_indices) == 0:
        if input_path != output_path:
            shutil.copyfile(input_path, output_path)
        return len(mono) / framerate

    start_idx = max(0, int((active_indices[0] - 1) * frame_len))
    end_idx = min(len(mono), int((active_indices[-1] + 2) * frame_len))

    trimmed_samples = samples[start_idx:end_idx]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(n_channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(trimmed_samples.tobytes())

    return round(len(trimmed_samples) / framerate, 3)


_VOICE_FRAME_S = 0.02


def _voiced_frames(samples: np.ndarray, framerate: int) -> np.ndarray:
    """Per-20ms flags for clear voice in the vocal stem (within 20 dB of its loud parts)."""
    mono = samples.mean(axis=1) if samples.ndim > 1 else samples
    frame = max(1, int(framerate * _VOICE_FRAME_S))
    n = len(mono) // frame
    if n == 0:
        return np.zeros(0, dtype=bool)
    rms = np.sqrt(np.mean(np.square(mono[: n * frame].astype(np.float64).reshape(n, frame)), axis=1))
    loud = float(np.percentile(rms, 95))
    return rms > loud * 0.1 if loud > 0 else np.zeros(n, dtype=bool)


def _extend_over_speech(
    voiced: np.ndarray,
    framerate: int,
    start: int,
    end: int,
    max_after_s: float = 1.5,
    max_before_s: float = 0.5,
    bridge_s: float = 0.2,
) -> tuple[int, int]:
    """Grow [start, end) (in samples) to cover voice that runs on past its edges.

    Short dips (< bridge_s) inside a word count as speech; the growth is capped
    so laughter or a separate remark further away is still kept.
    """
    if voiced.size == 0:
        return start, end
    frame = framerate * _VOICE_FRAME_S
    bridge = max(1, int(bridge_s / _VOICE_FRAME_S))

    def walk(index: int, step: int, limit: int) -> int:
        last_voiced = index
        quiet = 0
        position = index
        while 0 <= position + step < voiced.size and abs(position + step - index) <= limit:
            position += step
            if voiced[position]:
                last_voiced = position
                quiet = 0
            else:
                quiet += 1
                if quiet > bridge:
                    break
        return last_voiced

    end_frame = min(voiced.size - 1, int(end / frame))
    start_frame = min(voiced.size - 1, int(start / frame))
    new_end = walk(end_frame, 1, int(max_after_s / _VOICE_FRAME_S)) + 1
    new_start = walk(start_frame, -1, int(max_before_s / _VOICE_FRAME_S))
    return min(start, int(new_start * frame)), max(end, int(new_end * frame))


def gated_vocals(
    vocals_path: Path,
    segments: list[dict[str, Any]],
    output_path: Path,
    pad_ms: int = 150,
    fade_ms: int = 60,
) -> Path:
    """Mute dialogue spans in vocals stem with soft cross-fades.
    
    Restores laughter, crowd sounds, and non-verbal human reactions from Demucs
    vocals stem without leaking original English speech into the dub.
    """
    with wave.open(str(vocals_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    dtype = np.int16 if sampwidth == 2 else np.int32
    samples = np.frombuffer(raw, dtype=dtype).copy()
    if n_channels > 1:
        samples = samples.reshape(-1, n_channels)

    pad_frames = int((pad_ms / 1000.0) * framerate)
    fade_frames = max(1, int((fade_ms / 1000.0) * framerate))
    fade_in = np.linspace(0.0, 1.0, fade_frames)
    fade_out = np.linspace(1.0, 0.0, fade_frames)
    if n_channels > 1:
        fade_in = fade_in.reshape(-1, 1)
        fade_out = fade_out.reshape(-1, 1)

    voiced = _voiced_frames(samples, framerate)
    for seg in segments:
        s = max(0, int(float(seg.get("start", 0.0)) * framerate) - pad_frames)
        e = min(len(samples), int(float(seg.get("end", 0.0)) * framerate) + pad_frames)
        # Whisper's segment edges are often early: extend the mute over the
        # speech that is still going on, or the original voice leaks under the dub.
        s, e = _extend_over_speech(voiced, framerate, s, e)
        if e <= s:
            continue

        # Fade out before speech window
        fade_out_start = max(0, s - fade_frames)
        if s > fade_out_start:
            actual_fo_len = s - fade_out_start
            curve = fade_out[:actual_fo_len]
            samples[fade_out_start:s] = (samples[fade_out_start:s] * curve).astype(dtype)

        # Zero out dialogue window
        samples[s:e] = 0

        # Fade back in after speech window
        fade_in_end = min(len(samples), e + fade_frames)
        if fade_in_end > e:
            actual_fi_len = fade_in_end - e
            curve = fade_in[:actual_fi_len]
            samples[e:fade_in_end] = (samples[e:fade_in_end] * curve).astype(dtype)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(n_channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(samples.tobytes())

    return output_path
