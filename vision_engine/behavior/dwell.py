from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from vision_engine.behavior.zones import RestrictedZone
from vision_engine.detectors.base import Detection


class DwellState(str, Enum):
    OUTSIDE = "outside"
    OBSERVING = "observing"
    LOITERING_CANDIDATE = "loitering_candidate"
    EXITED = "exited"


@dataclass
class _TrackZoneRecord:
    state: DwellState
    first_seen_ts: float
    last_inside_ts: float
    event_emitted: bool = False
    entry_count: int = 0


@dataclass(frozen=True)
class ZoneLoiterEvent:
    """Emitted once per continuous presence when dwell exceeds loiter_threshold_sec."""

    camera_id: str
    zone_id: str
    zone_name: str
    track_id: int
    dwell_seconds: float
    entry_count: int
    confidence: float


class DwellStateMachine:
    """Tracks per-(camera, zone, track_id) dwell states with grace period and duplicate suppression."""

    def __init__(self, grace_period_sec: float = 2.0, min_box_area_norm: float = 0.002) -> None:
        self._grace_period_sec = grace_period_sec
        self._min_box_area_norm = min_box_area_norm
        self._records: dict[tuple[str, str, int], _TrackZoneRecord] = {}

    def get_state(self, camera_id: str, zone_id: str, track_id: int) -> DwellState:
        rec = self._records.get((camera_id, zone_id, track_id))
        return rec.state if rec is not None else DwellState.OUTSIDE

    def update(
        self,
        camera_id: str,
        zones: list[RestrictedZone],
        detections: list[Detection],
        frame_width: int,
        frame_height: int,
        now: float,
    ) -> list[ZoneLoiterEvent]:
        """Advance dwell state machine and return newly triggered loitering candidate events."""
        frame_area = max(frame_width * frame_height, 1)
        events: list[ZoneLoiterEvent] = []
        active_keys_this_frame: set[tuple[str, str, int]] = set()

        for zone in zones:
            if not zone.enabled:
                continue

            for det in detections:
                if det.track_id is None:
                    continue

                x1, y1, x2, y2 = det.bbox_xyxy
                box_area_norm = max(0, (x2 - x1) * (y2 - y1)) / frame_area
                if box_area_norm < self._min_box_area_norm:
                    continue

                if not zone.contains_pixel_point(det.foot_point, frame_width, frame_height):
                    continue

                key = (camera_id, zone.zone_id, det.track_id)
                active_keys_this_frame.add(key)
                rec = self._records.get(key)

                if rec is None or rec.state == DwellState.EXITED:
                    new_entry_count = (rec.entry_count + 1) if rec is not None else 1
                    rec = _TrackZoneRecord(
                        state=DwellState.OUTSIDE,
                        first_seen_ts=now,
                        last_inside_ts=now,
                        event_emitted=False,
                        entry_count=new_entry_count,
                    )
                    self._records[key] = rec
                else:
                    rec.last_inside_ts = now

                dwell_sec = now - rec.first_seen_ts
                if dwell_sec >= zone.loiter_threshold_sec:
                    rec.state = DwellState.LOITERING_CANDIDATE
                    if not rec.event_emitted:
                        rec.event_emitted = True
                        events.append(
                            ZoneLoiterEvent(
                                camera_id=camera_id,
                                zone_id=zone.zone_id,
                                zone_name=zone.zone_name,
                                track_id=det.track_id,
                                dwell_seconds=dwell_sec,
                                entry_count=rec.entry_count,
                                confidence=det.confidence,
                            )
                        )
                elif dwell_sec >= zone.observe_threshold_sec:
                    if not rec.event_emitted:
                        rec.state = DwellState.OBSERVING
                else:
                    if not rec.event_emitted:
                        rec.state = DwellState.OUTSIDE

        for key, rec in list(self._records.items()):
            if key[0] != camera_id or key in active_keys_this_frame:
                continue
            if rec.state == DwellState.EXITED:
                continue
            if (now - rec.last_inside_ts) >= self._grace_period_sec:
                rec.state = DwellState.EXITED
                rec.event_emitted = False

        return events
