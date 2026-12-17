from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from vision_engine.risk.engine import SignalContribution, SignalRegistry


class AssetStatus(str, Enum):
    PRESENT = "Present"
    MOVEMENT_DETECTED = "Movement Detected"
    TEMPORARILY_OCCLUDED = "Temporarily Occluded"
    MISSING_CANDIDATE = "Missing Candidate"
    RESTORED = "Restored"


@dataclass(frozen=True)
class AssetDetection:
    """Single detected object bbox in pixel coordinates."""

    bbox_xyxy: tuple[int, int, int, int]
    confidence: float
    class_name: str


@dataclass(frozen=True)
class AssetConfig:
    missing_grace_sec: float = 5.0
    occlusion_grace_sec: float = 3.0
    movement_iou_threshold: float = 0.65
    restore_iou_threshold: float = 0.50


@dataclass
class AssetState:
    asset_id: str
    asset_name: str
    object_class: str
    anchor_bbox: tuple[int, int, int, int]
    status: AssetStatus = AssetStatus.PRESENT
    last_seen_ts: float = 0.0
    missing_since_ts: float | None = None
    last_matched_bbox: tuple[int, int, int, int] | None = None


def _compute_iou(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _center_distance(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
    acx, acy = (box_a[0] + box_a[2]) / 2.0, (box_a[1] + box_a[3]) / 2.0
    bcx, bcy = (box_b[0] + box_b[2]) / 2.0, (box_b[1] + box_b[3]) / 2.0
    return math.hypot(acx - bcx, acy - bcy)


class ProtectedAssetMonitor:
    """Monitors anchored assets and distinguishes occlusion from movement or disappearance."""

    def __init__(self, config: AssetConfig | None = None) -> None:
        self.config = config or AssetConfig()
        self._assets: dict[str, AssetState] = {}

    @property
    def assets(self) -> list[AssetState]:
        return list(self._assets.values())

    def register_asset(
        self,
        asset_id: str,
        asset_name: str,
        object_class: str,
        anchor_bbox: tuple[int, int, int, int],
        now: float = 0.0,
    ) -> AssetState:
        state = AssetState(
            asset_id=asset_id,
            asset_name=asset_name,
            object_class=object_class,
            anchor_bbox=anchor_bbox,
            status=AssetStatus.PRESENT,
            last_seen_ts=now,
            last_matched_bbox=anchor_bbox,
        )
        self._assets[asset_id] = state
        return state

    def clear(self) -> None:
        self._assets.clear()

    def update(
        self,
        detections: list[AssetDetection],
        now: float,
    ) -> list[tuple[AssetState, str]]:
        """Update all registered assets. Returns list of (state, signal_name) transitions."""
        person_boxes = [d.bbox_xyxy for d in detections if d.class_name == "person"]
        alerts: list[tuple[AssetState, str]] = []

        for asset in self._assets.values():
            prev_status = asset.status
            candidates = [d for d in detections if d.class_name == asset.object_class]

            # Match closest same-class detection to the anchor
            best_det: AssetDetection | None = None
            best_iou = 0.0
            best_dist = float("inf")
            for cand in candidates:
                iou = _compute_iou(asset.anchor_bbox, cand.bbox_xyxy)
                dist = _center_distance(asset.anchor_bbox, cand.bbox_xyxy)
                if iou > best_iou or (iou == best_iou and dist < best_dist):
                    best_iou = iou
                    best_dist = dist
                    best_det = cand

            if best_det is not None:
                asset.last_seen_ts = now
                asset.missing_since_ts = None
                asset.last_matched_bbox = best_det.bbox_xyxy

                if best_iou >= self.config.movement_iou_threshold:
                    if prev_status in (AssetStatus.MISSING_CANDIDATE, AssetStatus.MOVEMENT_DETECTED):
                        asset.status = AssetStatus.RESTORED
                    else:
                        asset.status = AssetStatus.PRESENT
                elif best_iou >= self.config.restore_iou_threshold and prev_status == AssetStatus.MISSING_CANDIDATE:
                    asset.status = AssetStatus.RESTORED
                else:
                    asset.status = AssetStatus.MOVEMENT_DETECTED
                    if prev_status != AssetStatus.MOVEMENT_DETECTED:
                        alerts.append((asset, "asset_movement"))
                continue

            # Not detected in this frame
            if asset.missing_since_ts is None:
                asset.missing_since_ts = now
            missing_sec = now - asset.missing_since_ts

            occluded_by_person = any(_compute_iou(asset.anchor_bbox, pb) > 0.10 for pb in person_boxes)
            if occluded_by_person or missing_sec < self.config.occlusion_grace_sec:
                asset.status = AssetStatus.TEMPORARILY_OCCLUDED
            elif missing_sec >= self.config.missing_grace_sec:
                asset.status = AssetStatus.MISSING_CANDIDATE
                if prev_status != AssetStatus.MISSING_CANDIDATE:
                    alerts.append((asset, "asset_missing_candidate"))

        return alerts


def register_asset_signals(registry: SignalRegistry) -> None:
    """Plug V2 asset protection signals into the existing RiskEngine SignalRegistry."""
    weights = {
        "asset_movement": 25,
        "asset_missing_candidate": 35,
    }
    for sig_name, weight in weights.items():
        def _make_fn(name: str, w: int):
            def _fn(ctx: dict, ts: str) -> SignalContribution | None:
                if name in ctx.get("asset_signals", []):
                    return SignalContribution(
                        name=name,
                        weight=w,
                        timestamp=ts,
                        detail=f"Protected asset signal: {name}",
                    )
                return None
            return _fn
        registry.register(sig_name, _make_fn(sig_name, weight))