from __future__ import annotations

import numpy as np

from vision_engine.behavior.tampering import (
    CameraTamperingDetector,
    TamperingConfig,
    register_tampering_signals,
)
from vision_engine.risk.engine import RiskEngine, create_default_registry


def _textured_frame(seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(40, 220, size=(360, 640, 3), dtype=np.uint8)


def test_obstruction_and_sudden_darkness() -> None:
    det = CameraTamperingDetector(TamperingConfig(confirm_frames=3))
    det.update(_textured_frame(1))
    dark = np.full((360, 640, 3), 5, dtype=np.uint8)
    assert det.update(dark) == []
    assert det.update(dark) == []
    sigs = det.update(dark)
    assert "tamper_obstruction_or_dark" in sigs


def test_blur_detected() -> None:
    det = CameraTamperingDetector(TamperingConfig(confirm_frames=3))
    det.update(_textured_frame(2))
    # Smooth gradient (has variance so not flat obstruction, but near-zero Laplacian)
    grad = np.tile(np.linspace(30, 220, 640, dtype=np.uint8), (360, 1))
    blur_frame = np.stack([grad, grad, grad], axis=-1)
    det.update(blur_frame)
    det.update(blur_frame)
    assert "tamper_blur" in det.update(blur_frame)


def test_frozen_frame_detected() -> None:
    det = CameraTamperingDetector(TamperingConfig(frozen_confirm_frames=3))
    still = _textured_frame(3)
    det.update(still)
    assert "tamper_frozen_frame" not in det.update(still)
    assert "tamper_frozen_frame" not in det.update(still)
    assert "tamper_frozen_frame" in det.update(still)


def test_tampering_signals_register_into_risk_engine() -> None:
    reg = create_default_registry()
    register_tampering_signals(reg)
    engine = RiskEngine(registry=reg)
    res = engine.assess({"tampering_signals": ["tamper_obstruction_or_dark"]})
    assert res.risk_score == 40
    assert res.risk_level == "Medium"