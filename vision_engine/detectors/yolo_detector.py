from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO

from vision_engine.detectors.base import BaseDetector, Detection

logger = logging.getLogger("vision_engine.detectors.yolo")

PERSON_CLASS_ID = 0
OOM_STEPDOWN_SIZES = (480, 320)


class YOLOPersonDetector(BaseDetector):
    """YOLOv8 person detector & ByteTrack tracker with automatic CUDA selection and OOM fallback."""

    def __init__(
        self,
        model_path: Path,
        imgsz: int = 640,
        confidence: float = 0.45,
        device: str = "auto",
        tracker_cfg: str = "bytetrack.yaml",
    ) -> None:
        self._model_path = Path(model_path)
        self._model_path.parent.mkdir(parents=True, exist_ok=True)
        self._imgsz = imgsz
        self._confidence = confidence
        self._device = self._resolve_device(device)
        self._tracker_cfg = tracker_cfg

        logger.info(
            "Loading YOLO model from '%s' (requested_device=%s, active_device=%s, imgsz=%d, conf=%.2f)",
            self._model_path,
            device,
            self._device,
            self._imgsz,
            self._confidence,
        )
        self._model = YOLO(str(self._model_path))

    @staticmethod
    def _resolve_device(requested: str) -> str:
        if requested == "cpu":
            return "cpu"
        if requested == "cuda":
            if torch.cuda.is_available():
                return "cuda"
            logger.warning("CUDA requested but unavailable; falling back to CPU.")
            return "cpu"
        return "cuda" if torch.cuda.is_available() else "cpu"

    @property
    def active_device(self) -> str:
        return self._device

    @property
    def active_imgsz(self) -> int:
        return self._imgsz

    @staticmethod
    def _is_cuda_oom(exc: Exception) -> bool:
        if isinstance(exc, torch.cuda.OutOfMemoryError):
            return True
        return isinstance(exc, RuntimeError) and "out of memory" in str(exc).lower()

    def _execute_with_oom_fallback(self, fn):
        while True:
            try:
                return fn()
            except Exception as exc:
                if self._device == "cuda" and self._is_cuda_oom(exc):
                    logger.error("CUDA out-of-memory at imgsz=%d: %s", self._imgsz, exc)
                    torch.cuda.empty_cache()

                    smaller_sizes = [s for s in OOM_STEPDOWN_SIZES if s < self._imgsz]
                    if smaller_sizes:
                        self._imgsz = smaller_sizes[0]
                        logger.warning("Retrying inference with reduced imgsz=%d on CUDA.", self._imgsz)
                        continue

                    logger.warning("No smaller imgsz available; falling back to CPU.")
                    self._device = "cpu"
                    continue
                raise

    @staticmethod
    def _parse_boxes(results) -> list[Detection]:
        detections: list[Detection] = []
        if not results or results[0].boxes is None:
            return detections

        boxes = results[0].boxes
        for box in boxes:
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            conf = float(box.conf[0].item())
            cls_id = int(box.cls[0].item())
            track_id = int(box.id[0].item()) if box.id is not None else None
            detections.append(
                Detection(
                    bbox_xyxy=(x1, y1, x2, y2),
                    confidence=conf,
                    class_id=cls_id,
                    class_name="person",
                    track_id=track_id,
                )
            )
        return detections

    def detect(self, frame: np.ndarray) -> list[Detection]:
        if frame is None or frame.size == 0:
            return []
        results = self._execute_with_oom_fallback(
            lambda: self._model.predict(
                source=frame,
                imgsz=self._imgsz,
                conf=self._confidence,
                classes=[PERSON_CLASS_ID],
                device=self._device,
                verbose=False,
            )
        )
        return self._parse_boxes(results)

    def track(self, frame: np.ndarray) -> list[Detection]:
        """Run YOLOv8 detection + ByteTrack tracking with persistent track IDs."""
        if frame is None or frame.size == 0:
            return []
        results = self._execute_with_oom_fallback(
            lambda: self._model.track(
                source=frame,
                imgsz=self._imgsz,
                conf=self._confidence,
                classes=[PERSON_CLASS_ID],
                device=self._device,
                persist=True,
                tracker=self._tracker_cfg,
                verbose=False,
            )
        )
        return self._parse_boxes(results)