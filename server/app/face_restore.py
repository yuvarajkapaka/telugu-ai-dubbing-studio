"""Sharpen Wav2Lip's 96x96 mouths with a face-restoration model, blending back only the mouth.

Runs inside the IndicF5 venv (same process as lipsync_worker.py). Restoring the whole
face would subtly change identity and flicker from frame to frame, so only a feathered
lower-face region is replaced.

Supported ONNX models (from the facefusion model zoo):
  gpen_bfr_256.onnx  - ~15 ms/frame on an RTX 4050; academic/non-commercial licence.
  gfpgan_1.4.onnx    - ~77 ms/frame; Apache-2.0.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys

import cv2
import numpy as np

logger = logging.getLogger("lipsync_worker")

# Normalised 5-point alignment templates: eye L, eye R, nose, mouth L, mouth R (image-left first).
_TEMPLATES = {
    "ffhq": np.array(
        [[0.37691676, 0.46864664], [0.62285697, 0.46912813], [0.50123859, 0.61331904],
         [0.39308822, 0.72541100], [0.61150205, 0.72490465]], dtype=np.float32),
    "arcface_128": np.array(
        [[0.36167656, 0.40387734], [0.63696719, 0.40235469], [0.50019687, 0.56044219],
         [0.38710391, 0.72160547], [0.61507734, 0.72034453]], dtype=np.float32),
}


class MouthRestorer:
    def __init__(self, model_path: str, strength: float = 0.85) -> None:
        import onnxruntime as ort
        import torch  # loads CUDA/cuDNN DLLs that ONNX Runtime reuses

        with contextlib.redirect_stdout(sys.stderr):  # keep stdout clean for the JSON reply
            if hasattr(ort, "preload_dlls"):
                ort.preload_dlls(directory=os.path.join(os.path.dirname(torch.__file__), "lib"))
            options = ort.SessionOptions()
            options.log_severity_level = 3
            self.session = ort.InferenceSession(
                model_path,
                sess_options=options,
                providers=[("CUDAExecutionProvider", {"cudnn_conv_algo_search": "HEURISTIC"}), "CPUExecutionProvider"],
            )
        model_input = self.session.get_inputs()[0]
        self.input_name = model_input.name
        self.size = int(model_input.shape[-1])
        template = "ffhq" if "gfpgan" in os.path.basename(model_path).lower() else "arcface_128"
        self.template = _TEMPLATES[template] * self.size
        self.strength = float(np.clip(strength, 0.0, 1.0))
        self.mask = self._mouth_mask()
        logger.info(
            "Mouth restorer %s (%dpx) on %s",
            os.path.basename(model_path), self.size, self.session.get_providers()[0],
        )

    def _mouth_mask(self) -> np.ndarray:
        s = self.size
        mouth = (self.template[3] + self.template[4]) / 2.0
        mouth_width = float(np.linalg.norm(self.template[4] - self.template[3]))
        mask = np.zeros((s, s), dtype=np.float32)
        # Both lips, the mouth corners and a little chin; stays below the nose.
        center = (int(round(mouth[0])), int(round(mouth[1] + mouth_width * 0.06)))
        axes = (int(round(mouth_width * 0.82)), int(round(mouth_width * 0.55)))
        cv2.ellipse(mask, center, axes, 0, 0, 360, 1.0, -1)
        return cv2.GaussianBlur(mask, (0, 0), s * 0.027)

    @staticmethod
    def _ordered(landmarks: np.ndarray) -> np.ndarray:
        lm = np.asarray(landmarks, dtype=np.float32).reshape(5, 2).copy()
        if lm[0, 0] > lm[1, 0]:
            lm[[0, 1]] = lm[[1, 0]]
        if lm[3, 0] > lm[4, 0]:
            lm[[3, 4]] = lm[[4, 3]]
        return lm

    def restore(self, frame: np.ndarray, landmarks: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        s = self.size
        matrix, _ = cv2.estimateAffinePartial2D(self._ordered(landmarks), self.template, method=cv2.LMEDS)
        if matrix is None:
            return frame
        crop = cv2.warpAffine(frame, matrix, (s, s), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

        x = crop[:, :, ::-1].astype(np.float32) / 255.0
        x = ((x - 0.5) / 0.5).transpose(2, 0, 1)[np.newaxis]
        y = self.session.run(None, {self.input_name: x})[0][0]
        y = ((np.clip(y, -1.0, 1.0) + 1.0) / 2.0).transpose(1, 2, 0)
        restored = (y * 255.0).round().astype(np.uint8)[:, :, ::-1]

        # Paste back only inside the face's bounding box instead of warping the whole frame.
        inverse = cv2.invertAffineTransform(matrix)
        corners = np.array([[0, 0, 1], [s, 0, 1], [0, s, 1], [s, s, 1]], dtype=np.float32) @ inverse.T
        x0, y0 = np.floor(corners.min(axis=0)).astype(int)
        x1, y1 = np.ceil(corners.max(axis=0)).astype(int)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 <= x0 or y1 <= y0:
            return frame
        roi_inverse = inverse.copy()
        roi_inverse[:, 2] -= (x0, y0)
        size = (x1 - x0, y1 - y0)
        back = cv2.warpAffine(restored, roi_inverse, size, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        alpha = cv2.warpAffine(self.mask, roi_inverse, size, flags=cv2.INTER_LINEAR)[:, :, np.newaxis] * self.strength
        out = frame.copy()
        region = out[y0:y1, x0:x1].astype(np.float32)
        out[y0:y1, x0:x1] = (back.astype(np.float32) * alpha + region * (1.0 - alpha)).astype(np.uint8)
        return out
