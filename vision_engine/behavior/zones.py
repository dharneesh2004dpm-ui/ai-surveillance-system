from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger("vision_engine.behavior.zones")


@dataclass(frozen=True)
class RestrictedZone:
    """Normalized polygon ROI (coordinates in [0.0, 1.0])."""

    zone_id: str
    zone_name: str
    polygon: tuple[tuple[float, float], ...]
    observe_threshold_sec: float = 3.0
    loiter_threshold_sec: float = 5.0
    enabled: bool = True

    def to_pixel_polygon(self, width: int, height: int) -> np.ndarray:
        pts = [[int(x * width), int(y * height)] for x, y in self.polygon]
        return np.array(pts, dtype=np.int32)

    def contains_pixel_point(self, point: tuple[int, int], width: int, height: int) -> bool:
        if not self.enabled or len(self.polygon) < 3:
            return False
        poly = self.to_pixel_polygon(width, height)
        return cv2.pointPolygonTest(poly, (float(point[0]), float(point[1])), False) >= 0


def load_zones_config(path: Path) -> dict[str, list[RestrictedZone]]:
    """Load per-camera normalized polygon zones from JSON."""
    if not path.exists():
        logger.warning("Zones config '%s' not found; starting with no zones.", path)
        return {}

    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    result: dict[str, list[RestrictedZone]] = {}
    for cam_id, zone_list in raw.get("cameras", {}).items():
        zones: list[RestrictedZone] = []
        for item in zone_list:
            zones.append(
                RestrictedZone(
                    zone_id=str(item["zone_id"]),
                    zone_name=str(item["zone_name"]),
                    polygon=tuple((float(p[0]), float(p[1])) for p in item["polygon"]),
                    observe_threshold_sec=float(item.get("observe_threshold_sec", 3.0)),
                    loiter_threshold_sec=float(item.get("loiter_threshold_sec", 5.0)),
                    enabled=bool(item.get("enabled", True)),
                )
            )
        result[str(cam_id)] = zones
    return result


def draw_zones(frame: np.ndarray, zones: list[RestrictedZone]) -> None:
    """Draw semi-transparent polygon zone overlays onto a BGR frame."""
    h, w = frame.shape[:2]
    overlay = frame.copy()

    for zone in zones:
        if not zone.enabled or len(zone.polygon) < 3:
            continue
        poly = zone.to_pixel_polygon(w, h)
        cv2.fillPoly(overlay, [poly], (0, 140, 255))
        cv2.polylines(frame, [poly], isClosed=True, color=(0, 165, 255), thickness=2)
        anchor = tuple(poly[0])
        cv2.putText(
            frame,
            zone.zone_name,
            (int(anchor[0]) + 6, max(22, int(anchor[1]) + 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 200, 255),
            2,
            cv2.LINE_AA,
        )

    cv2.addWeighted(overlay, 0.16, frame, 0.84, 0, frame)