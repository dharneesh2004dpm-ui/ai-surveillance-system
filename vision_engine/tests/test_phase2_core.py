from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from vision_engine.behavior.dwell import DwellState, DwellStateMachine
from vision_engine.behavior.zones import RestrictedZone
from vision_engine.detectors.base import Detection
from vision_engine.evidence.recorder import EvidenceRecorder, RollingFrameBuffer
from vision_engine.risk.engine import RiskEngine, SignalContribution, SignalRegistry
from vision_engine.utils.security import sanitize_url


def _make_zone() -> RestrictedZone:
    return RestrictedZone(
        zone_id="z1",
        zone_name="Entry",
        polygon=((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)),
        observe_threshold_sec=3.0,
        loiter_threshold_sec=5.0,
    )


def _person_inside(track_id: int = 1) -> Detection:
    # Frame 1000x1000 -> foot point (500, 500) is inside [200..800, 200..800]
    return Detection(
        bbox_xyxy=(450, 300, 550, 500),
        confidence=0.9,
        class_id=0,
        class_name="person",
        track_id=track_id,
    )


def test_sanitize_url_masks_credentials() -> None:
    raw = "rtsp://admin:SuperSecret123@192.168.1.50:554/stream1"
    safe = sanitize_url(raw)
    assert "admin" not in safe
    assert "SuperSecret123" not in safe
    assert safe == "rtsp://***:***@192.168.1.50:554/stream1"


def test_dwell_thresholds_and_duplicate_suppression() -> None:
    zone = _make_zone()
    sm = DwellStateMachine(grace_period_sec=2.0)
    det = [_person_inside(1)]

    assert sm.update("cam0", [zone], det, 1000, 1000, now=0.0) == []
    assert sm.get_state("cam0", "z1", 1) == DwellState.OUTSIDE

    assert sm.update("cam0", [zone], det, 1000, 1000, now=3.5) == []
    assert sm.get_state("cam0", "z1", 1) == DwellState.OBSERVING

    events = sm.update("cam0", [zone], det, 1000, 1000, now=5.5)
    assert len(events) == 1
    assert events[0].track_id == 1
    assert sm.get_state("cam0", "z1", 1) == DwellState.LOITERING_CANDIDATE

    # Staying inside longer must NOT emit duplicate events
    assert sm.update("cam0", [zone], det, 1000, 1000, now=8.0) == []
    assert sm.update("cam0", [zone], det, 1000, 1000, now=12.0) == []


def test_dwell_grace_period_and_reentry() -> None:
    zone = _make_zone()
    sm = DwellStateMachine(grace_period_sec=2.0)
    det = [_person_inside(7)]

    sm.update("cam0", [zone], det, 1000, 1000, now=0.0)
    # Brief 1.0s tracking loss (< 2.0s grace) must NOT reset timer
    sm.update("cam0", [zone], [], 1000, 1000, now=1.0)
    assert sm.get_state("cam0", "z1", 7) == DwellState.OUTSIDE

    # Reappears at 5.2s -> triggers immediately because timer wasn't reset
    events = sm.update("cam0", [zone], det, 1000, 1000, now=5.2)
    assert len(events) == 1
    assert events[0].entry_count == 1

    # Leaves for >= 2.0s -> exits cleanly
    sm.update("cam0", [zone], [], 1000, 1000, now=8.0)
    assert sm.get_state("cam0", "z1", 7) == DwellState.EXITED

    # Re-enters and stays > 5s -> triggers new event with entry_count == 2
    sm.update("cam0", [zone], det, 1000, 1000, now=10.0)
    events2 = sm.update("cam0", [zone], det, 1000, 1000, now=15.5)
    assert len(events2) == 1
    assert events2[0].entry_count == 2


def test_risk_engine_no_double_counting_and_extensibility() -> None:
    engine = RiskEngine()
    assessment = engine.assess(
        {"zone_id": "z1", "zone_name": "Entry", "dwell_seconds": 16.0, "entry_count": 2},
        timestamp_iso="2026-12-15T12:00:00+00:00",
    )
    # zone_entry (25) + dwell (35) + repeat_entry (20) = 80 -> Critical
    assert assessment.risk_score == 80
    assert assessment.risk_level == "Critical"
    assert len(assessment.contributing_signals) == 3

    # Verify V2 signal can register without modifying RiskEngine
    reg = SignalRegistry()
    reg.register("v2_crouch", lambda ctx, ts: SignalContribution("v2_crouch", 15, ts))
    with pytest.raises(ValueError, match="already registered"):
        reg.register("v2_crouch", lambda ctx, ts: None)


def test_rolling_buffer_is_bounded_and_recorder_writes_snapshot_and_clip(tmp_path: Path) -> None:
    buf = RollingFrameBuffer(max_frames=3)
    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    for _ in range(10):
        buf.push(frame)
    assert len(buf.snapshot_frames()) == 3

    recorder = EvidenceRecorder(
        evidence_dir=tmp_path,
        pre_event_seconds=0.5,
        post_event_seconds=0.0,
        fps=10.0,
    )
    recorder.push_frame("cam0", frame, now_monotonic=1.0)
    snap, clip = recorder.trigger_incident_evidence("inc_test", "cam0", frame, now_monotonic=1.0)
    recorder.shutdown()

    assert snap is not None and snap.exists()
    assert clip is not None and clip.exists()