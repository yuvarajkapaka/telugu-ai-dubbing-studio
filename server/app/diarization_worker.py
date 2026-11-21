from __future__ import annotations

import json
import os
import sys
import traceback
import wave
from pathlib import Path

import numpy as np
import torch


def main() -> None:
    try:
        from pyannote.audio import Pipeline
    except Exception:
        _write_error("pyannote.audio could not be imported in the diarization environment.")
        return

    token = (
        os.environ.get("HF_TOKEN")
        or os.environ.get("HUGGINGFACE_HUB_TOKEN")
        or os.environ.get("PYANNOTE_AUTH_TOKEN")
    )
    try:
        pipeline = Pipeline.from_pretrained(
            os.environ.get("DIARIZATION_MODEL_ID", "pyannote/speaker-diarization-community-1"),
            token=token,
        )
    except Exception as exc:
        _write_error(
            "community-1 could not be loaded. Accept its Hugging Face conditions "
            f"and verify HF_TOKEN. {type(exc).__name__}: {_safe_detail(exc)}"
        )
        traceback.print_exc(file=sys.stderr)
        return

    device = "cpu"
    if torch.cuda.is_available():
        try:
            pipeline.to(torch.device("cuda"))
            device = "cuda"
        except Exception as exc:
            print(f"Could not move diarization to CUDA, using CPU: {exc}", file=sys.stderr)
    print(f"Diarization pipeline ready on {device}.", file=sys.stderr, flush=True)

    for line in sys.stdin:
        try:
            request = json.loads(line)
            if request.get("ping"):
                _write({"ok": True, "device": device})
                continue
            audio_path = str(Path(request["audio_path"]))

            # Load in-memory waveform tensor to bypass Windows libtorchcodec/FFmpeg DLL limitations
            with wave.open(audio_path, "rb") as wf:
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                sr = wf.getframerate()
                raw = wf.readframes(wf.getnframes())

            dtype = np.int16 if sampwidth == 2 else np.int32
            samples = np.frombuffer(raw, dtype=dtype).astype(np.float32)
            samples /= (32768.0 if sampwidth == 2 else 2147483648.0)
            if n_channels > 1:
                waveform = torch.from_numpy(samples.reshape(-1, n_channels).T)
            else:
                waveform = torch.from_numpy(samples).unsqueeze(0)

            audio_input = {"waveform": waveform, "sample_rate": sr}
            output = pipeline(audio_input)
            diarization = getattr(output, "speaker_diarization", output)
            raw_turns = [
                (float(turn.start), float(turn.end), str(speaker))
                for turn, speaker in diarization
            ]
            labels = sorted({item[2] for item in raw_turns}, key=lambda label: next(
                item[0] for item in raw_turns if item[2] == label
            ))
            label_map = {label: f"speaker-{index + 1}" for index, label in enumerate(labels)}
            turns = []
            for index, (start, end, label) in enumerate(raw_turns):
                overlaps = [
                    label_map[other_label]
                    for other_index, (other_start, other_end, other_label) in enumerate(raw_turns)
                    if other_index != index
                    and other_label != label
                    and min(end, other_end) - max(start, other_start) > 0
                ]
                turns.append(
                    {
                        "start": start,
                        "end": end,
                        "speaker_id": label_map[label],
                        "overlaps": sorted(set(overlaps)),
                    }
                )
            _write({"ok": True, "turns": turns})
            if device == "cuda":
                torch.cuda.empty_cache()
        except Exception as exc:
            _write_error(
                f"Speaker diarization failed for the uploaded audio. "
                f"{type(exc).__name__}: {_safe_detail(exc)}"
            )
            traceback.print_exc(file=sys.stderr)


def _write(payload: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def _write_error(message: str) -> None:
    _write({"ok": False, "error": message})


def _safe_detail(error: Exception) -> str:
    detail = str(error)
    for name in ("HF_TOKEN", "HUGGINGFACE_HUB_TOKEN", "PYANNOTE_AUTH_TOKEN"):
        token = os.environ.get(name)
        if token:
            detail = detail.replace(token, "[redacted-token]")
    return detail[:600]


if __name__ == "__main__":
    main()
