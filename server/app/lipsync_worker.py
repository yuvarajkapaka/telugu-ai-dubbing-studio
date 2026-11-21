from __future__ import annotations

import json
import logging
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import librosa
import numpy as np
import scipy.signal
import soundfile as sf
import torch

from lipsync_model import Wav2Lip

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("lipsync_worker")

# Wav2Lip acoustic parameters
SAMPLE_RATE = 16_000
N_FFT = 800
HOP_SIZE = 200
WIN_SIZE = 800
NUM_MELS = 80
FMIN = 55
FMAX = 7600
REF_LEVEL_DB = 20.0
MIN_LEVEL_DB = -100.0
MAX_ABS_VALUE = 4.0
PREEMPHASIS_COEFF = 0.97
MEL_FRAMES_PER_SEC = 80.0
SYNC_MEL_STEP_SIZE = 16


def preemphasis(signal: np.ndarray, coeff: float = PREEMPHASIS_COEFF) -> np.ndarray:
    return scipy.signal.lfilter([1, -coeff], [1], signal)


def compute_mel_spectrogram(wav_path: Path) -> tuple[np.ndarray, float]:
    wav, sr = sf.read(str(wav_path))
    if sr != SAMPLE_RATE:
        wav = librosa.resample(wav, orig_sr=sr, target_sr=SAMPLE_RATE)
    if wav.ndim > 1:
        wav = np.mean(wav, axis=1)

    wav = np.ascontiguousarray(wav, dtype=np.float32)
    duration_s = len(wav) / SAMPLE_RATE

    D = librosa.stft(
        preemphasis(wav, PREEMPHASIS_COEFF),
        n_fft=N_FFT,
        hop_length=HOP_SIZE,
        win_length=WIN_SIZE,
        window="hann",
        center=True,
        pad_mode="reflect",
    )
    magnitude = np.abs(D)
    mel_basis = librosa.filters.mel(
        sr=SAMPLE_RATE,
        n_fft=N_FFT,
        n_mels=NUM_MELS,
        fmin=FMIN,
        fmax=FMAX,
    )
    mel = np.dot(mel_basis, magnitude)
    mel_db = 20.0 * np.log10(np.maximum(1e-5, mel)) - REF_LEVEL_DB
    norm_mel = (2.0 * MAX_ABS_VALUE) * ((mel_db - MIN_LEVEL_DB) / (-MIN_LEVEL_DB)) - MAX_ABS_VALUE
    norm_mel = np.clip(norm_mel, -MAX_ABS_VALUE, MAX_ABS_VALUE).astype(np.float32)
    return norm_mel, duration_s


def reinhard_color_transfer_lab(
    source_bgr: np.ndarray,
    target_bgr: np.ndarray,
    mask: np.ndarray | None = None,
    prev_stats: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None = None,
    ema_alpha: float = 0.20,
) -> tuple[np.ndarray, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    """
    Performs Reinhard color transfer in CIELAB color space.
    Anchors color statistics on the lower-face / mouth region to eliminate
    color shift, purple/blue distortion, and mismatch between synthetic
    mouth and actor's natural skin pigmentation.
    """
    src_lab = cv2.cvtColor(source_bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    tgt_lab = cv2.cvtColor(target_bgr, cv2.COLOR_BGR2Lab).astype(np.float32)

    if mask is not None and np.sum(mask > 0.1) > 40:
        valid_px = mask > 0.1
        src_px = src_lab[valid_px]
        tgt_px = tgt_lab[valid_px]
    else:
        src_px = src_lab.reshape(-1, 3)
        tgt_px = tgt_lab.reshape(-1, 3)

    src_mean = np.mean(src_px, axis=0)
    src_std = np.maximum(np.std(src_px, axis=0), 1e-4)
    tgt_mean = np.mean(tgt_px, axis=0)
    tgt_std = np.maximum(np.std(tgt_px, axis=0), 1e-4)

    # Smooth color statistics over consecutive frames using EMA
    if prev_stats is not None:
        p_src_m, p_src_s, p_tgt_m, p_tgt_s = prev_stats
        src_mean = (1.0 - ema_alpha) * p_src_m + ema_alpha * src_mean
        src_std = (1.0 - ema_alpha) * p_src_s + ema_alpha * src_std
        tgt_mean = (1.0 - ema_alpha) * p_tgt_m + ema_alpha * tgt_mean
        tgt_std = (1.0 - ema_alpha) * p_tgt_s + ema_alpha * tgt_std

    curr_stats = (src_mean, src_std, tgt_mean, tgt_std)

    res_lab = tgt_lab.copy()
    # Match chromaticity (a: green-red, b: blue-yellow)
    for c in (1, 2):
        scale = np.clip(src_std[c] / tgt_std[c], 0.70, 1.35)
        res_lab[:, :, c] = (tgt_lab[:, :, c] - tgt_mean[c]) * scale + src_mean[c]

    # For L (luminance), match gently to prevent blowing out teeth highlights or darkening mouth
    scale_L = np.clip(src_std[0] / tgt_std[0], 0.85, 1.15)
    res_lab[:, :, 0] = (tgt_lab[:, :, 0] - tgt_mean[0]) * scale_L + src_mean[0]

    res_lab = np.clip(res_lab, 0.0, 255.0).astype(np.uint8)
    res_bgr = cv2.cvtColor(res_lab, cv2.COLOR_Lab2BGR)
    return res_bgr, curr_stats


def create_anatomical_mask(
    crop_h: int,
    crop_w: int,
    lm: np.ndarray | None,
    x1: int,
    y1: int,
) -> np.ndarray:
    """
    Constructs an anatomically guided lip mask based on facial landmarks.
    Stops strictly at the upper lip vermilion border (preserving mustache/philtrum)
    and lower lip margin (preserving chin/beard). Avoids boxy or oversized blur halos.
    """
    mask = np.zeros((crop_h, crop_w), dtype=np.float32)
    if lm is not None:
        m_left = lm[3]
        m_right = lm[4]
        nose = lm[2]

        mouth_cx = int(round(((m_left[0] + m_right[0]) / 2.0) - x1))
        mouth_cy = int(round(((m_left[1] + m_right[1]) / 2.0) - y1))
        nose_y = int(round(nose[1] - y1))

        mouth_span = float(np.linalg.norm(m_left - m_right))
        radius_x = int(round(mouth_span * 0.60))

        dist_to_nose = max(4, mouth_cy - nose_y)
        ry_top = min(int(round(mouth_span * 0.30)), int(dist_to_nose * 0.60))
        ry_bottom = int(round(mouth_span * 0.42))

        # Upper ellipse (stops below mustache)
        cv2.ellipse(mask, (mouth_cx, mouth_cy), (radius_x, ry_top), 0, 180, 360, 1.0, -1)
        # Lower ellipse (stops above chin)
        cv2.ellipse(mask, (mouth_cx, mouth_cy), (radius_x, ry_bottom), 0, 0, 180, 1.0, -1)
    else:
        mouth_cx = crop_w // 2
        mouth_cy = int(crop_h * 0.68)
        radius_x = int(crop_w * 0.22)
        radius_y = int(crop_h * 0.14)
        cv2.ellipse(mask, (mouth_cx, mouth_cy), (radius_x, radius_y), 0, 0, 360, 1.0, -1)

    # Adaptive feathering: clean edge transition without blurry outer halo
    mask = cv2.GaussianBlur(mask, (11, 11), 3.0)
    return np.clip(mask, 0.0, 1.0)[:, :, np.newaxis]


class VisualLipSyncWorker:
    def __init__(
        self,
        model_path: Path,
        yunet_path: Path,
        device: str | None = None,
    ) -> None:
        self.model_path = Path(model_path).resolve()
        self.yunet_path = Path(yunet_path).resolve()
        if device is None:
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        else:
            self.device = torch.device(device)

        logger.info("Initializing Wav2Lip GAN model on device: %s", self.device)
        t0 = time.perf_counter()
        if self.device.type == "cuda":
            torch.cuda.reset_peak_memory_stats()

        self.model = Wav2Lip().to(self.device)
        ckpt = torch.load(str(self.model_path), map_location=self.device, weights_only=False)
        sd = ckpt["state_dict"] if "state_dict" in ckpt else ckpt
        clean_sd = {k.replace("module.", ""): v for k, v in sd.items()}
        self.model.load_state_dict(clean_sd, strict=True)
        self.model.eval()
        self.init_time_s = time.perf_counter() - t0
        logger.info("Wav2Lip GAN initialized in %.2f seconds", self.init_time_s)

    def process(
        self,
        source_video_path: Path,
        audio_path: Path,
        output_video_path: Path,
        segments: list[dict[str, Any]],
        full_audio_path: Path | None = None,
        batch_size: int = 32,
        smooth_window: int = 5,
        restore_model_path: str | None = None,
        restore_strength: float = 0.85,
    ) -> dict[str, Any]:
        source_video_path = Path(source_video_path).resolve()
        audio_path = Path(audio_path).resolve()
        output_video_path = Path(output_video_path).resolve()
        output_video_path.parent.mkdir(parents=True, exist_ok=True)
        if full_audio_path is not None:
            full_audio_path = Path(full_audio_path).resolve()

        t_total_start = time.perf_counter()

        # Step 1: Read video properties and all frames
        cap = cv2.VideoCapture(str(source_video_path))
        if not cap.isOpened():
            raise RuntimeError(f"Could not open source video: {source_video_path}")

        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if fps <= 0:
            fps = 24.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        logger.info(
            "Video specs: %dx%d @ %.2f fps, total %d frames (%.2fs)",
            w, h, fps, total_frames, total_frames / fps,
        )

        detector = cv2.FaceDetectorYN.create(
            model=str(self.yunet_path),
            config="",
            input_size=(w, h),
            score_threshold=0.6,
            nms_threshold=0.3,
            top_k=5000,
        )

        # Step 2: Compute audio mel spectrogram (16kHz for Wav2Lip)
        mel, audio_dur = compute_mel_spectrogram(audio_path)
        logger.info("Audio mel computed: shape %s, duration %.2fs", mel.shape, audio_dur)

        # Step 3: Fast sampled detection & multi-speaker tracking
        t0_detect = time.perf_counter()
        all_frames: list[np.ndarray] = []
        raw_boxes: list[tuple[int, int, int, int] | None] = []
        raw_landmarks: list[np.ndarray | None] = []

        # Read all frames into RAM
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            all_frames.append(frame)
        cap.release()

        # Detect on sampled frames (every 2nd frame) for speed
        sample_step = 2
        sampled_detections: dict[int, tuple[tuple[int, int, int, int], np.ndarray] | None] = {}

        # Track active speaker face coordinates to handle multi-speaker scenes.
        # Segments are ordered, so advance a cursor instead of scanning every segment per frame.
        speaker_face_anchors: dict[str, tuple[float, float, float]] = {}
        segment_windows = []
        for segment in segments:
            start = float(segment.get("start", segment.get("original_speech_start", 0.0)))
            dubbed = float(segment.get("final_output_duration_seconds", 0.0))
            original = float(segment.get("original_duration_seconds", 0.0))
            # Cover the whole original speaking window too: when the Telugu line ends
            # early, Wav2Lip closes the mouth instead of leaving the original speaker's
            # lips moving with no sound.
            end = start + max(dubbed, original)
            segment_windows.append((start, end, segment))
        segment_cursor = 0
        ambiguous_multi_face_frames_skipped = 0

        for i in range(0, len(all_frames), sample_step):
            t_sec = i / fps
            while segment_cursor < len(segment_windows) and t_sec > segment_windows[segment_cursor][1]:
                segment_cursor += 1
            active_seg: dict[str, Any] | None = None
            if segment_cursor < len(segment_windows):
                start, end, candidate = segment_windows[segment_cursor]
                if start <= t_sec <= end:
                    active_seg = candidate

            if active_seg is not None:
                spk_id = str(active_seg.get("speaker_id", "speaker-1"))
                _, faces = detector.detect(all_frames[i])
                if faces is not None and len(faces) > 0:
                    if len(faces) == 1:
                        chosen = faces[0]
                    else:
                        # Multi-speaker scene: pick face closest to established speaker anchor
                        if spk_id in speaker_face_anchors:
                            ref_cx, ref_cy, ref_sz = speaker_face_anchors[spk_id]

                            def _dist_to_anchor(fc: np.ndarray) -> float:
                                fc_cx = fc[0] + fc[2] / 2.0
                                fc_cy = fc[1] + fc[3] / 2.0
                                fc_sz = max(fc[2], fc[3])
                                return float(math.hypot(fc_cx - ref_cx, fc_cy - ref_cy) + abs(fc_sz - ref_sz) * 0.5)

                            chosen = min(faces, key=_dist_to_anchor)
                        else:
                            # Do not guess that the largest face is the active speaker.
                            # Wait until a single-face frame establishes this speaker's anchor.
                            sampled_detections[i] = None
                            ambiguous_multi_face_frames_skipped += 1
                            continue

                    box = chosen[0:4].astype(int)
                    fx, fy, fw, fh = box
                    cx = fx + fw // 2
                    cy = fy + fh // 2
                    # Wav2Lip was trained on tight face boxes (S3FD) padded only at the
                    # bottom to keep the chin. A loose square crop shrinks the mouth inside
                    # the 96x96 input and produces blurred, misplaced lips.
                    pad_bottom = max(4, int(round(fh * 0.10)))
                    x1 = max(0, fx)
                    y1 = max(0, fy)
                    x2 = min(w, fx + fw)
                    y2 = min(h, fy + fh + pad_bottom)
                    if x2 - x1 < 8 or y2 - y1 < 8:
                        sampled_detections[i] = None
                        continue
                    size = max(fw, fh)
                    lm = chosen[4:14].reshape((5, 2))
                    sampled_detections[i] = ((x1, y1, x2, y2), lm)

                    # Update speaker face anchor
                    speaker_face_anchors[spk_id] = (float(cx), float(cy), float(size))
                else:
                    sampled_detections[i] = None
            else:
                sampled_detections[i] = None

        # Interpolate sampled detections across odd frames
        for i in range(len(all_frames)):
            if i in sampled_detections:
                det = sampled_detections[i]
                if det is not None:
                    raw_boxes.append(det[0])
                    raw_landmarks.append(det[1])
                else:
                    raw_boxes.append(None)
                    raw_landmarks.append(None)
            else:
                prev_det = sampled_detections.get(i - 1)
                next_det = sampled_detections.get(i + 1)
                if prev_det is not None and next_det is not None:
                    b_prev, lm_prev = prev_det
                    b_next, lm_next = next_det
                    interp_box = (
                        int(round((b_prev[0] + b_next[0]) / 2.0)),
                        int(round((b_prev[1] + b_next[1]) / 2.0)),
                        int(round((b_prev[2] + b_next[2]) / 2.0)),
                        int(round((b_prev[3] + b_next[3]) / 2.0)),
                    )
                    interp_lm = (lm_prev + lm_next) / 2.0
                    raw_boxes.append(interp_box)
                    raw_landmarks.append(interp_lm)
                elif prev_det is not None:
                    raw_boxes.append(prev_det[0])
                    raw_landmarks.append(prev_det[1])
                elif next_det is not None:
                    raw_boxes.append(next_det[0])
                    raw_landmarks.append(next_det[1])
                else:
                    raw_boxes.append(None)
                    raw_landmarks.append(None)

        detect_time = time.perf_counter() - t0_detect
        logger.info(
            "Face detection on %d frames completed in %.2fs (%.1f fps)",
            len(all_frames), detect_time, len(all_frames) / max(0.001, detect_time),
        )

        # Scene-cut detection: identify shot changes to prevent smoothing across cuts
        is_cut = [False] * len(all_frames)
        for i in range(1, len(all_frames)):
            b_prev = raw_boxes[i - 1]
            b_curr = raw_boxes[i]
            if b_prev is not None and b_curr is not None:
                c_prev = ((b_prev[0] + b_prev[2]) / 2.0, (b_prev[1] + b_prev[3]) / 2.0)
                c_curr = ((b_curr[0] + b_curr[2]) / 2.0, (b_curr[1] + b_curr[3]) / 2.0)
                dist = math.hypot(c_curr[0] - c_prev[0], c_curr[1] - c_prev[1])
                sz_prev = b_prev[2] - b_prev[0]
                sz_curr = b_curr[2] - b_curr[0]
                # If face jumps > 15% of frame width or size ratio > 1.6, mark cut
                if dist > 0.15 * w or (sz_prev > 0 and (sz_curr / sz_prev > 1.6 or sz_curr / sz_prev < 0.6)):
                    is_cut[i] = True

        # Temporal smoothing of BOTH bounding boxes AND landmarks within each continuous shot
        smoothed_boxes: list[tuple[int, int, int, int] | None] = []
        smoothed_landmarks: list[np.ndarray | None] = []

        for i in range(len(raw_boxes)):
            box = raw_boxes[i]
            lm = raw_landmarks[i]
            if box is None or lm is None:
                smoothed_boxes.append(None)
                smoothed_landmarks.append(None)
                continue

            # Gather valid neighbors within continuous shot window
            valid_indices = [i]
            # Left neighbors
            for j in range(i - 1, max(-1, i - smooth_window - 1), -1):
                if is_cut[j + 1] or raw_boxes[j] is None or raw_landmarks[j] is None:
                    break
                valid_indices.append(j)
            # Right neighbors
            for j in range(i + 1, min(len(raw_boxes), i + smooth_window + 1)):
                if is_cut[j] or raw_boxes[j] is None or raw_landmarks[j] is None:
                    break
                valid_indices.append(j)

            b_neighs = [raw_boxes[j] for j in valid_indices if raw_boxes[j] is not None]
            lm_neighs = [raw_landmarks[j] for j in valid_indices if raw_landmarks[j] is not None]

            if b_neighs:
                sx1 = int(round(float(np.mean([b[0] for b in b_neighs]))))
                sy1 = int(round(float(np.mean([b[1] for b in b_neighs]))))
                sx2 = int(round(float(np.mean([b[2] for b in b_neighs]))))
                sy2 = int(round(float(np.mean([b[3] for b in b_neighs]))))
                smoothed_boxes.append((sx1, sy1, sx2, sy2))
            else:
                smoothed_boxes.append(box)

            if lm_neighs:
                slm = np.mean(lm_neighs, axis=0)
                smoothed_landmarks.append(slm)
            else:
                smoothed_landmarks.append(lm)

        # Step 4: Wav2Lip neural inference on active face crops (NATIVE BGR)
        infer_indices = [i for i, b in enumerate(smoothed_boxes) if b is not None]
        logger.info("Frames requiring mouth synchronization: %d / %d", len(infer_indices), len(all_frames))

        t0_infer = time.perf_counter()
        generated_mouths: dict[int, np.ndarray] = {}

        for batch_start in range(0, len(infer_indices), batch_size):
            batch_idxs = infer_indices[batch_start : batch_start + batch_size]
            batch_face_tensors: list[np.ndarray] = []
            batch_audio_tensors: list[np.ndarray] = []

            for idx in batch_idxs:
                frame = all_frames[idx]
                box = smoothed_boxes[idx]
                assert box is not None
                x1, y1, x2, y2 = box
                crop = frame[y1:y2, x1:x2]
                crop_resized = cv2.resize(crop, (96, 96))
                crop_norm = crop_resized.astype(np.float32) / 255.0

                masked = crop_norm.copy()
                masked[48:, :] = 0.0

                # NATIVE BGR - NO cv2.cvtColor(..., COLOR_BGR2RGB)!
                # Wav2Lip was trained natively on BGR images.
                ft = np.concatenate([masked, crop_norm], axis=2)
                ft = np.transpose(ft, (2, 0, 1))
                batch_face_tensors.append(ft)

                # Wav2Lip pairs frame t with the 16 mel steps (0.2 s) starting at t.
                # Centering the window made mouths react ~100 ms before the audio.
                m_start = int(idx * MEL_FRAMES_PER_SEC / fps)
                m_end = m_start + SYNC_MEL_STEP_SIZE
                if m_start < 0:
                    m_chunk = mel[:, :SYNC_MEL_STEP_SIZE]
                elif m_end > mel.shape[1]:
                    m_chunk = mel[:, -SYNC_MEL_STEP_SIZE:]
                else:
                    m_chunk = mel[:, m_start:m_end]

                if m_chunk.shape[1] < SYNC_MEL_STEP_SIZE:
                    pad_len = SYNC_MEL_STEP_SIZE - m_chunk.shape[1]
                    m_chunk = np.pad(m_chunk, ((0, 0), (0, pad_len)), mode="constant")

                batch_audio_tensors.append(m_chunk[np.newaxis, :, :])

            f_batch = torch.FloatTensor(np.array(batch_face_tensors)).to(self.device)
            a_batch = torch.FloatTensor(np.array(batch_audio_tensors)).to(self.device)

            with torch.no_grad():
                preds = self.model(a_batch, f_batch)

            preds_np = preds.cpu().numpy().transpose(0, 2, 3, 1)
            for k, idx in enumerate(batch_idxs):
                # NATIVE BGR prediction (no BGR2RGB/RGB2BGR channel swap)
                pred_bgr = (np.clip(preds_np[k], 0.0, 1.0) * 255.0).astype(np.uint8)
                generated_mouths[idx] = pred_bgr

        if self.device.type == "cuda":
            torch.cuda.synchronize()
        infer_time = time.perf_counter() - t0_infer
        logger.info(
            "Wav2Lip neural inference completed in %.2fs (%.1f fps)",
            infer_time, len(infer_indices) / max(0.001, infer_time),
        )

        # Step 5: Anatomical lip blending & Reinhard CIELAB color alignment
        t0_blend = time.perf_counter()
        restorer = None
        restored_frames = 0
        if restore_model_path and generated_mouths:
            try:
                from face_restore import MouthRestorer

                restorer = MouthRestorer(restore_model_path, strength=restore_strength)
            except Exception as exc:
                logger.warning("Mouth restoration unavailable (%s); using plain Wav2Lip.", exc)
        output_frames: list[np.ndarray] = []
        prev_color_stats: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None = None

        for idx, frame in enumerate(all_frames):
            if idx not in generated_mouths:
                prev_color_stats = None  # Reset color EMA across gaps
                output_frames.append(frame)
                continue

            # Reset color EMA on scene cuts to avoid cross-shot color bleeding
            if is_cut[idx]:
                prev_color_stats = None

            box = smoothed_boxes[idx]
            assert box is not None
            x1, y1, x2, y2 = box
            crop_h, crop_w = y2 - y1, x2 - x1
            if crop_h <= 0 or crop_w <= 0:
                output_frames.append(frame)
                continue

            pred_bgr = generated_mouths[idx]
            pred_resized = cv2.resize(pred_bgr, (crop_w, crop_h), interpolation=cv2.INTER_CUBIC)
            orig_crop = frame[y1:y2, x1:x2]

            lm = smoothed_landmarks[idx]

            # Construct anatomical lip mask (protecting mustache, stubble, and chin)
            anat_mask = create_anatomical_mask(crop_h, crop_w, lm, x1, y1)

            # Apply Reinhard color transfer in CIELAB space with temporal EMA smoothing
            color_matched, prev_color_stats = reinhard_color_transfer_lab(
                orig_crop,
                pred_resized,
                mask=anat_mask[:, :, 0],
                prev_stats=prev_color_stats,
                ema_alpha=0.20,
            )

            # High-fidelity alpha composite
            blended = (color_matched * anat_mask + orig_crop * (1.0 - anat_mask)).astype(np.uint8)
            out_f = frame.copy()
            out_f[y1:y2, x1:x2] = blended
            if restorer is not None and lm is not None:
                try:
                    out_f = restorer.restore(out_f, lm)
                    restored_frames += 1
                except Exception as exc:  # never lose the frame over restoration
                    logger.warning("Mouth restoration failed on frame %d: %s", idx, exc)
            output_frames.append(out_f)

        blend_time = time.perf_counter() - t0_blend
        logger.info("Anatomical feathered blending completed in %.2fs", blend_time)

        # Step 6: Video Assembly & High-Fidelity Audio Preservation
        t0_render = time.perf_counter()
        temp_video = output_video_path.with_name(f"temp_lipsync_{output_video_path.stem}.mp4")
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(temp_video), fourcc, fps, (w, h))
        for f in output_frames:
            writer.write(f)
        writer.release()

        # Determine audio source for final render:
        # If full_audio_path (e.g. 24kHz / stereo MP4) is provided, use it directly!
        final_audio_src = str(full_audio_path) if full_audio_path is not None and full_audio_path.is_file() else str(audio_path)

        # Check if we can stream copy the audio (if final_audio_src has AAC audio stream)
        can_copy_audio = final_audio_src.lower().endswith(".mp4")

        if can_copy_audio:
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-i", str(temp_video),
                "-i", final_audio_src,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-c:a", "copy",
                "-shortest",
                "-movflags", "+faststart",
                str(output_video_path),
            ]
        else:
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-i", str(temp_video),
                "-i", final_audio_src,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                str(output_video_path),
            ]

        res = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 and can_copy_audio:
            # Fallback if stream copy fails
            logger.warning("FFmpeg audio copy failed; re-encoding audio with aac at high quality")
            ffmpeg_fallback = [
                "ffmpeg", "-y",
                "-i", str(temp_video),
                "-i", final_audio_src,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                str(output_video_path),
            ]
            res = subprocess.run(ffmpeg_fallback, capture_output=True, text=True, check=False)

        if temp_video.is_file():
            temp_video.unlink()
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg render error: {res.stderr[-1000:]}")

        render_time = time.perf_counter() - t0_render
        total_time = time.perf_counter() - t_total_start
        peak_vram_mb = (
            torch.cuda.max_memory_allocated() / 1e6 if self.device.type == "cuda" else 0.0
        )

        logger.info(
            "Lip-synced video rendered at: %s (%.2f MB)",
            output_video_path, output_video_path.stat().st_size / 1e6,
        )

        return {
            "ok": True,
            "output_video": str(output_video_path),
            "init_time_s": round(self.init_time_s, 3),
            "detect_time_s": round(detect_time, 3),
            "infer_time_s": round(infer_time, 3),
            "blend_time_s": round(blend_time, 3),
            "render_time_s": round(render_time, 3),
            "total_time_s": round(total_time, 3),
            "processed_frames": len(all_frames),
            "lip_synced_frames": len(infer_indices),
            "restored_frames": restored_frames,
            "ambiguous_multi_face_frames_skipped": ambiguous_multi_face_frames_skipped,
            "peak_vram_mb": round(peak_vram_mb, 1),
            "device": str(self.device),
        }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "--stdin":
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input)
    else:
        req_line = sys.stdin.readline()
        if not req_line:
            return
        payload = json.loads(req_line)

    try:
        model_path = Path(payload["model_path"])
        yunet_path = Path(payload["yunet_path"])
        source_video = Path(payload["source_video"])
        audio_path = Path(payload["audio_path"])
        output_video = Path(payload["output_video"])
        full_audio_path = Path(payload["full_audio_path"]) if "full_audio_path" in payload and payload["full_audio_path"] else None
        segments = payload.get("segments", [])
        batch_size = int(payload.get("batch_size", 32))
        smooth_window = int(payload.get("smooth_window", 5))

        worker = VisualLipSyncWorker(model_path, yunet_path)
        metrics = worker.process(
            source_video,
            audio_path,
            output_video,
            segments,
            full_audio_path=full_audio_path,
            batch_size=batch_size,
            smooth_window=smooth_window,
            restore_model_path=payload.get("restore_model_path"),
            restore_strength=float(payload.get("restore_strength", 0.85)),
        )
        print(json.dumps(metrics, ensure_ascii=False), flush=True)
    except Exception as exc:
        logger.exception("VisualLipSyncWorker failed: %s", exc)
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
