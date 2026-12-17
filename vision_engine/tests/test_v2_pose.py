from __future__ import annotations

import numpy as np

from vision_engine.behavior.posture import (
    L_ANKLE,
    L_HIP,
    L_KNEE,
    L_SHOULDER,
    L_WRIST,
    R_HIP,
    R_SHOULDER,
    PostureConfig,
    PostureTemporalValidator,
    detect_raw_posture_signals,
    register_posture_signals,
)
from vision_engine.risk.engine import RiskEngine, create_default_registry


def _empty_kpts() -> np.ndarray:
    return np.zeros((17, 3), dtype=np.float32)


def test_missing_keypoints_returns_no_signals() -> None:
    assert detect_raw_posture_signals(_empty_kpts()) == set()


def test_reach_high_and_crouch_trigger_climb_candidate() -> None:
    kpts = _empty_kpts()
    kpts[L_SHOULDER] = [100, 100, 0.9]
    kpts[R_SHOULDER] = [140, 100, 0.9]
    kpts[L_HIP] = [100, 200, 0.9]
    kpts[R_HIP] = [140, 200, 0.9]
    kpts[L_KNEE] = [160, 210, 0.9]   # bent knee
    kpts[L_ANKLE] = [140, 280, 0.9]
    kpts[L_WRIST] = [100, 40, 0.9]   # wrist well above shoulder

    sigs = detect_raw_posture_signals(kpts)
    assert "posture_crouch" in sigs
    assert "posture_reach_high" in sigs
    assert "posture_climb_candidate" in sigs


def test_bend_detected_on_tilted_torso() -> None:
    kpts = _empty_kpts()
    kpts[L_SHOULDER] = [200, 120, 0.9]
    kpts[R_SHOULDER] = [230, 120, 0.9]
    kpts[L_HIP] = [100, 200, 0.9]
    kpts[R_HIP] = [130, 200, 0.9]
    assert "posture_bend" in detect_raw_posture_signals(kpts)


def test_temporal_validator_requires_n_consecutive_frames() -> None:
    val = PostureTemporalValidator(PostureConfig(confirm_frames=3))
    assert val.update(1, {"posture_crouch"}) == []
    assert val.update(1, {"posture_crouch"}) == []
    assert val.update(1, {"posture_crouch"}) == ["posture_crouch"]
    assert val.update(1, set()) == []


def test_posture_signals_register_into_risk_engine() -> None:
    reg = create_default_registry()
    register_posture_signals(reg)
    engine = RiskEngine(registry=reg)
    res = engine.assess({"zone_id": "z1", "dwell_seconds": 6.0, "posture_signals": ["posture_crouch"]})
    # zone_entry(25) + dwell(20) + posture_crouch(15) = 60 (High)
    assert res.risk_score == 60
    assert res.risk_level == "High"