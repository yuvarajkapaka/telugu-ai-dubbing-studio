"""Long-lived Demucs separation worker (runs inside .venv-diarization).

Reads one JSON request per line on stdin and writes one JSON response per line
on stdout. Keeping the process alive avoids re-importing torch and reloading
the model for every job.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
import wave
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import torch


def _write(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def _read_wav(path: Path) -> tuple[torch.Tensor, int]:
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if width != 2:
        raise ValueError(f"Expected 16-bit PCM input, got {width * 8}-bit.")
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    samples = samples.reshape(-1, channels).T.copy()
    return torch.from_numpy(samples), rate


def main() -> None:
    from demucs.api import Separator, save_audio

    device = "cuda" if torch.cuda.is_available() else "cpu"
    separators: dict[str, Separator] = {}

    def get_separator(model: str) -> Separator:
        if model not in separators:
            with redirect_stdout(sys.stderr):
                separators[model] = Separator(model=model, device=device, progress=False)
        return separators[model]

    for line in sys.stdin:
        try:
            request = json.loads(line)
            model = request.get("model", "htdemucs")
            started = time.perf_counter()
            separator = get_separator(model)
            if request.get("ping"):
                _write({"ok": True, "device": device, "load_seconds": round(time.perf_counter() - started, 3)})
                continue

            wav, rate = _read_wav(Path(request["audio_path"]))
            with torch.inference_mode(), redirect_stdout(sys.stderr):
                _, stems = separator.separate_tensor(wav, rate)
            vocals = stems.pop("vocals")
            accompaniment = torch.zeros_like(vocals)
            for stem in stems.values():
                accompaniment += stem

            out_vocals = Path(request["vocals_path"])
            out_accompaniment = Path(request["accompaniment_path"])
            out_vocals.parent.mkdir(parents=True, exist_ok=True)
            kwargs = {"samplerate": separator.samplerate, "bits_per_sample": 16, "clip": "rescale"}
            save_audio(vocals.cpu(), str(out_vocals), **kwargs)
            save_audio(accompaniment.cpu(), str(out_accompaniment), **kwargs)
            if device == "cuda":
                torch.cuda.empty_cache()
            _write({"ok": True, "device": device, "seconds": round(time.perf_counter() - started, 3)})
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            _write({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:400]}"})


if __name__ == "__main__":
    main()
