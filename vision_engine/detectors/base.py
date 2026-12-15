from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Detection:
    """Single object detection result in pixel coordinates."""

    bbox_xyxy: tuple[int, int, int, int]
    confidence: float
    class_id: int
    class_name: str

    @property
    def foot_point(self) -> tuple[int, int]:
        """Bottom-center point of the bounding box (used for zone polygon checks)."""
        x1, _, x2, y2 = self.bbox_xyxy
        return ((x1 + x2) // 2, y2)


class BaseDetector(ABC):
    """Abstract detector interface so V1 detection and V2 pose models share a contract."""

    @property
    @abstractmethod
    def active_device(self) -> str:
        """Return the currently active inference device ('cuda' or 'cpu')."""

    @property
    @abstractmethod
    def active_imgsz(self) -> int:
        """Return the currently active inference image size."""

    @abstractmethod
    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run inference on a BGR OpenCV frame and return filtered detections."""