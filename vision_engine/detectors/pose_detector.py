from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO

logger = logging.getLogger("vision_engine.detectors.pose")


@dataclass(frozen=True)
class PosePerson:
    """Tracked person bbox with COCO-17 keypoints (x, y, conf)."""

    bbox_xyxy: tuple[int, int, int, int]
    confidence: float
    track_id: int | None
    keypoints: np.ndarray  # shape (17, 3): x, y, conf


class YOLOPoseDetector:
    """YOLOv8n-pose wrapper with automatic CUDA/CPU selection."""

    def __init__(
        self,
        model_path: Path = Path("models/yolov8n-pose.pt"),
        imgsz: int = 640,
        confidence: float = 0.45,
        device: str = "auto",
        tracker_cfg: str = "bytetrack.yaml",
    ) -> None:
        self._model_path = Path(model_path)
        self._model_path.parent.mkdir(parents=True, exist_ok=True)
        self._imgsz = imgsz
        self._confidence = confidence
        self._tracker_cfg = tracker_cfg
        self._device = "cuda" if (device != "cpu" and torch.cuda.is_available()) else "cpu"
        logger.info("Loading pose model '%s' on device=%s", self._model_path, self._device)
        self._model = YOLO(str(self._model_path))

    @property
    def active_device(self) -> str:
        return self._device

    def track(self, frame: np.ndarray) -> list[PosePerson]:
        if frame is None or frame.size == 0:
            return []
        results = self._model.track(
            source=frame,
            imgsz=self._imgsz,
            conf=self._confidence,
            device=self._device,
            persist=True,
            tracker=self._tracker_cfg,
            verbose=False,
        )
        if not results:
            return []
        res = results[0]
        if res.boxes is None or res.keypoints is None or res.keypoints.data is None:
            return []

        kpts_all = res.keypoints.data.cpu().numpy()
        persons: list[PosePerson] = []
        for idx, box in enumerate(res.boxes):
            if idx >= len(kpts_all):
                break
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            conf = float(box.conf[0].item())
            tid = int(box.id[0].item()) if box.id is not None else None
            persons.append(
                PosePerson(
                    bbox_xyxy=(x1, y1, x2, y2),
                    confidence=conf,
                    track_id=tid,
                    keypoints=kpts_all[idx],
                )
            )
        return persons