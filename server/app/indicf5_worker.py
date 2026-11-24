from __future__ import annotations

import functools
import json
import os
import sys
import time
from contextlib import nullcontext, redirect_stdout
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from transformers import AutoModel


def trim_silence_edges(audio: np.ndarray, thresh_ratio: float = 0.01) -> np.ndarray:
    if len(audio) == 0:
        return audio
    abs_audio = np.abs(audio)
    peak = float(np.max(abs_audio))
    if peak <= 1e-4:
        return audio
    thresh = peak * thresh_ratio
    active = np.where(abs_audio > thresh)[0]
    if len(active) == 0:
        return audio
    start = max(0, active[0] - 240)
    end = min(len(audio), active[-1] + 240)
    return audio[start:end]


def normalize_audio(audio: object) -> np.ndarray:
    values = np.asarray(audio)
    if values.ndim > 1:
        values = np.squeeze(values)
    if np.issubdtype(values.dtype, np.integer):
        info = np.iinfo(values.dtype)
        values = values.astype(np.float32) / max(abs(info.min), info.max)
    else:
        values = values.astype(np.float32)
    values = trim_silence_edges(values)
    peak = float(np.max(np.abs(values))) if len(values) > 0 else 0.0
    if peak > 1.0:
        values /= peak
    return np.clip(values, -1.0, 1.0)


def _set_nfe_step(model: object, nfe_step: int) -> None:
    """IndicF5's forward() never passes nfe_step, so wrap the infer_process it calls."""
    from f5_tts.infer import utils_infer

    module = sys.modules[type(model).__module__]
    module.infer_process = functools.partial(utils_infer.infer_process, nfe_step=nfe_step)


def _cache_reference_preprocessing(model: object) -> None:
    """Memoize F5's reference clean-up (pydub silence splitting + a temp WAV).

    IndicF5 re-runs it on every call although a job reuses one reference per
    speaker; caching it also stops one temp file leaking per synthesized line.
    """
    module = sys.modules[type(model).__module__]
    original = getattr(module, "_original_preprocess_ref_audio_text", None) or module.preprocess_ref_audio_text
    module._original_preprocess_ref_audio_text = original

    @functools.lru_cache(maxsize=64)
    def cached(path: str, mtime_ns: int, size: int, ref_text: str) -> tuple[str, str]:
        return original(path, ref_text, show_info=lambda *_: None)

    def preprocess(ref_audio_orig, ref_text, *args, **kwargs):
        try:
            stat = os.stat(ref_audio_orig)
        except OSError:
            return original(ref_audio_orig, ref_text, *args, **kwargs)
        return cached(str(ref_audio_orig), stat.st_mtime_ns, stat.st_size, ref_text)

    module.preprocess_ref_audio_text = preprocess
    module._cached_preprocess = preprocess


def _keep_vocoder_fp32(model: object) -> None:
    """Under half-precision autocast only the DiT should drop to bf16/fp16.

    Vocos' ISTFT head degrades in half precision (ComplexHalf), so decode runs in fp32.
    """
    vocoder = getattr(model, "vocoder", None)
    if vocoder is None or getattr(vocoder, "_fp32_decode", False):
        return
    original = vocoder.decode

    def decode(mel, *args, **kwargs):
        with torch.autocast("cuda", enabled=False):
            return original(mel.float(), *args, **kwargs)

    vocoder.decode = decode
    vocoder._fp32_decode = True


def main() -> None:
    model = None
    model_args: tuple[str, str | None, str, bool] | None = None
    patched_steps: int | None = None
    device = "cuda" if torch.cuda.is_available() else "cpu"

    for line in sys.stdin:
        try:
            request = json.loads(line)
            if request.get("engine") == "native":
                import native_voice_worker

                with redirect_stdout(sys.stderr):
                    result = native_voice_worker.synthesize(request, device)
                output_path = Path(request["output_path"])
                output_path.parent.mkdir(parents=True, exist_ok=True)
                sf.write(output_path, normalize_audio(result["audio"]), samplerate=24_000, format="WAV", subtype="PCM_16")
                print(json.dumps({"ok": True, "init_time_s": 0.0, "device": device, **result["meta"]}), flush=True)
                continue
            requested_args = (
                request["model_id"],
                request.get("cache_dir"),
                request["revision"],
                bool(request["local_files_only"]),
            )
            init_time_s = 0.0
            if model is None or model_args != requested_args:
                t_init = time.perf_counter()
                model_id, cache_dir, revision, local_files_only = requested_args
                kwargs = {
                    "trust_remote_code": True,
                    "revision": revision,
                    "local_files_only": local_files_only,
                }
                if cache_dir:
                    kwargs["cache_dir"] = cache_dir
                with redirect_stdout(sys.stderr):
                    loaded_model = AutoModel.from_pretrained(model_id, **kwargs)
                    if device == "cuda":
                        loaded_model.to("cuda")
                    model = loaded_model
                model_args = requested_args
                patched_steps = None
                _cache_reference_preprocessing(model)
                _keep_vocoder_fp32(model)
                init_time_s = round(time.perf_counter() - t_init, 3)

            nfe_step = int(request.get("nfe_step") or 32)
            if nfe_step != patched_steps:
                _set_nfe_step(model, nfe_step)
                patched_steps = nfe_step

            if request.get("warmup"):
                print(json.dumps({"ok": True, "init_time_s": init_time_s, "device": device}), flush=True)
                continue

            # Allow calibrated speed up to 3.0 to fit dialogue without clipping
            raw_speed = float(request.get("speed", 1.0))
            speed = max(0.95, min(3.0, raw_speed))
            if hasattr(model, "config"):
                model.config.speed = speed

            # Half precision runs the DiT on tensor cores; fp32 stays the default.
            precision = str(request.get("precision") or "fp32").lower()
            autocast_dtype = {"fp16": torch.float16, "bf16": torch.bfloat16}.get(precision)
            autocast = (
                torch.autocast("cuda", dtype=autocast_dtype)
                if autocast_dtype is not None and device == "cuda"
                else nullcontext()
            )

            t_infer = time.perf_counter()
            with torch.inference_mode(), autocast, redirect_stdout(sys.stderr):
                audio = model(
                    request["text"].strip(),
                    ref_audio_path=request["reference_audio_path"],
                    ref_text=request["reference_transcript"].strip(),
                )
            infer_time_s = round(time.perf_counter() - t_infer, 3)

            output_path = Path(request["output_path"])
            output_path.parent.mkdir(parents=True, exist_ok=True)
            norm = normalize_audio(audio)
            sf.write(
                output_path,
                norm,
                samplerate=24_000,
                format="WAV",
                subtype="PCM_16",
            )
            print(
                json.dumps({
                    "ok": True,
                    "init_time_s": init_time_s,
                    "infer_time_s": infer_time_s,
                    "device": device,
                    "speed_applied": speed,
                }),
                flush=True,
            )
        except Exception as exc:
            print(json.dumps({"ok": False, "error": str(exc)[:500]}), flush=True)


if __name__ == "__main__":
    main()
