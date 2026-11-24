"""Native-voice engine for the IndicF5 worker process.

A native neural voice (Microsoft edge-tts) speaks the line, so pronunciation and
rhythm are clean; OpenVoice V2's tone-colour converter then moves the timbre to
the speaker's reference. Runs inside the .venv-indicf5 worker (shares its torch).
"""
from __future__ import annotations

import asyncio
import math
import os
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

OPENVOICE_REPO = "myshell-ai/OpenVoiceV2"
SAMPLE_RATE = 24_000
# Fastest edge-tts rate used to fit a slot; atempo and shortening handle the rest.
# +50 % was tried and sounded rushed.
MAX_RATE_PERCENT = 25
# Median pitch above this counts as a female voice when choosing the base voice.
FEMALE_F0_HZ = 165.0


class _Converter:
    def __init__(self, device: str) -> None:
        import torch
        from huggingface_hub import hf_hub_download
        from openvoice import utils
        from openvoice.models import SynthesizerTrn

        config = hf_hub_download(OPENVOICE_REPO, "converter/config.json")
        checkpoint = hf_hub_download(OPENVOICE_REPO, "converter/checkpoint.pth")
        self.hps = utils.get_hparams_from_file(config)
        model = SynthesizerTrn(
            len(getattr(self.hps, "symbols", [])),
            self.hps.data.filter_length // 2 + 1,
            n_speakers=self.hps.data.n_speakers,
            **self.hps.model,
        ).to(device)
        state = torch.load(checkpoint, map_location=device, weights_only=False)["model"]
        model.load_state_dict(state, strict=False)
        self.model = model.eval()
        self.device = device
        self._targets: dict[tuple[str, int], object] = {}

    def _spec(self, audio: np.ndarray):
        import torch
        from openvoice.mel_processing import spectrogram_torch

        data = self.hps.data
        y = torch.FloatTensor(audio).to(self.device).unsqueeze(0)
        return spectrogram_torch(y, data.filter_length, data.sampling_rate, data.hop_length, data.win_length, center=False)

    def _embed(self, audio: np.ndarray):
        import torch

        with torch.no_grad():
            return self.model.ref_enc(self._spec(audio).transpose(1, 2)).unsqueeze(-1)

    def target(self, reference_path: str):
        import librosa

        key = (reference_path, os.stat(reference_path).st_mtime_ns)
        if key not in self._targets:
            audio, _ = librosa.load(reference_path, sr=self.hps.data.sampling_rate)
            self._targets[key] = self._embed(audio)
        return self._targets[key]

    def convert(self, audio: np.ndarray, reference_path: str, tau: float) -> np.ndarray:
        import torch

        spec = self._spec(audio)
        with torch.no_grad():
            out = self.model.voice_conversion(
                spec,
                torch.LongTensor([spec.size(-1)]).to(self.device),
                sid_src=self._embed(audio),
                sid_tgt=self.target(reference_path),
                tau=tau,
            )[0][0, 0]
        return out.cpu().float().numpy()


_converter: _Converter | None = None


def _get_converter(device: str) -> _Converter:
    global _converter
    if _converter is None:
        _converter = _Converter(device)
    return _converter


@lru_cache(maxsize=64)
def _median_f0(reference_path: str, mtime_ns: int) -> float:
    import librosa

    audio, sr = librosa.load(reference_path, sr=16_000)
    f0, voiced, _ = librosa.pyin(audio, fmin=60, fmax=400, sr=sr, frame_length=1024)
    return float(np.nanmedian(f0[voiced])) if voiced.any() else 0.0


def pick_gender(reference_path: str) -> tuple[str, float]:
    f0 = _median_f0(reference_path, os.stat(reference_path).st_mtime_ns)
    return ("female" if f0 > FEMALE_F0_HZ else "male"), f0


def _speak(text: str, voice: str, rate_percent: int, sr: int) -> np.ndarray:
    """edge-tts at the given rate, decoded, trimmed and resampled to `sr`."""
    import edge_tts
    import librosa

    fd, mp3 = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        rate = f"{rate_percent:+d}%"
        for attempt in range(3):
            try:
                asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(mp3))
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(1.5 * (attempt + 1))
        audio, _ = librosa.load(mp3, sr=sr)
    finally:
        try:
            os.remove(mp3)
        except OSError:
            pass
    trimmed, _ = librosa.effects.trim(audio, top_db=40)
    if trimmed.size == 0:
        raise RuntimeError("The native voice returned no speech.")
    return trimmed.astype(np.float32)


def fit_rate(natural_seconds: float, target_seconds: float | None) -> int:
    """edge-tts rate (percent) that brings a line of `natural_seconds` inside the slot."""
    if not target_seconds or target_seconds <= 0 or natural_seconds <= target_seconds * 0.98:
        return 0
    needed = natural_seconds / (target_seconds * 0.97) - 1.0
    return min(MAX_RATE_PERCENT, int(math.ceil(needed * 100)))


def synthesize(request: dict, device: str) -> dict:
    voices = request["voices"]  # {"male": ..., "female": ...}
    reference = request["reference_audio_path"]
    gender = request.get("gender") or "auto"
    f0 = None
    if gender not in voices:
        gender, f0 = pick_gender(reference)
    voice = voices[gender]
    text = request["text"].strip()
    target = request.get("target_duration")

    convert = bool(request.get("convert", True))
    converter = _get_converter(device) if convert else None
    # The converter works on 22.05 kHz audio; the studio's lines are 24 kHz.
    sr = converter.hps.data.sampling_rate if converter else SAMPLE_RATE

    t0 = time.perf_counter()
    audio = _speak(text, voice, 0, sr)
    rate = fit_rate(len(audio) / sr, target)
    if rate:
        audio = _speak(text, voice, rate, sr)
    tts_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    if converter is not None:
        import librosa

        audio = converter.convert(audio, reference, float(request.get("tau", 0.3)))
        audio = librosa.resample(audio, orig_sr=sr, target_sr=SAMPLE_RATE)
    convert_s = time.perf_counter() - t1
    converted = converter is not None
    return {
        "audio": audio,
        "meta": {
            "engine": "native",
            "voice": voice,
            "gender": gender,
            "reference_f0_hz": None if f0 is None else round(f0, 1),
            "rate_percent": rate,
            "converted": converted,
            "tts_time_s": round(tts_s, 3),
            "convert_time_s": round(convert_s, 3),
            "infer_time_s": round(tts_s + convert_s, 3),
        },
    }
