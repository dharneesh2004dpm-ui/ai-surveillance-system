from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from vision_engine.risk.engine import SignalContribution, SignalRegistry

# COCO-17 keypoint indices
L_SHOULDER, R_SHOULDER = 5, 6
L_WRIST, R_WRIST = 9, 10
L_HIP, R_HIP = 11, 12
L_KNEE, R_KNEE = 13, 14
L_ANKLE, R_ANKLE = 15, 16


@dataclass(frozen=True)
class PostureConfig:
    min_kp_conf: float = 0.35
    bend_angle_deg: float = 35.0
    crouch_knee_angle_deg: float = 125.0
    reach_margin_ratio: float = 0.15
    confirm_frames: int = 4


def _valid_pt(kpts: np.ndarray, idx: int, min_conf: float) -> tuple[float, float] | None:
    if kpts is None or kpts.shape[0] <= idx:
        return None
    x, y, conf = float(kpts[idx, 0]), float(kpts[idx, 1]), float(kpts[idx, 2])
    if conf < min_conf or (x == 0.0 and y == 0.0):
        return None
    return (x, y)


def _midpoint(p1: tuple[float, float] | None, p2: tuple[float, float] | None) -> tuple[float, float] | None:
    if p1 and p2:
        return ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
    return p1 or p2


def _joint_angle_deg(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
) -> float | None:
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    m1 = math.hypot(*v1)
    m2 = math.hypot(*v2)
    if m1 < 1e-3 or m2 < 1e-3:
        return None
    cos_theta = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (m1 * m2)))
    return math.degrees(math.acos(cos_theta))


def detect_raw_posture_signals(kpts: np.ndarray, cfg: PostureConfig | None = None) -> set[str]:
    """Return raw single-frame behavioral posture indicators (not proof of intent)."""
    c = cfg or PostureConfig()
    signals: set[str] = set()

    l_sh = _valid_pt(kpts, L_SHOULDER, c.min_kp_conf)
    r_sh = _valid_pt(kpts, R_SHOULDER, c.min_kp_conf)
    l_hip = _valid_pt(kpts, L_HIP, c.min_kp_conf)
    r_hip = _valid_pt(kpts, R_HIP, c.min_kp_conf)
    l_knee = _valid_pt(kpts, L_KNEE, c.min_kp_conf)
    r_knee = _valid_pt(kpts, R_KNEE, c.min_kp_conf)
    l_ank = _valid_pt(kpts, L_ANKLE, c.min_kp_conf)
    r_ank = _valid_pt(kpts, R_ANKLE, c.min_kp_conf)
    l_wr = _valid_pt(kpts, L_WRIST, c.min_kp_conf)
    r_wr = _valid_pt(kpts, R_WRIST, c.min_kp_conf)

    sh_mid = _midpoint(l_sh, r_sh)
    hip_mid = _midpoint(l_hip, r_hip)

    torso_len = 0.0
    if sh_mid and hip_mid:
        dx = sh_mid[0] - hip_mid[0]
        dy = hip_mid[1] - sh_mid[1]  # positive when shoulders are above hips
        torso_len = math.hypot(dx, dy)
        if torso_len > 10.0:
            inclination = math.degrees(math.atan2(abs(dx), max(dy, 1e-3)))
            if inclination >= c.bend_angle_deg:
                signals.add("posture_bend")

    # Crouching check via knee bend angle
    knee_bent = False
    for hip, knee, ank in ((l_hip, l_knee, l_ank), (r_hip, r_knee, r_ank)):
        if hip and knee and ank:
            angle = _joint_angle_deg(hip, knee, ank)
            if angle is not None and angle <= c.crouch_knee_angle_deg:
                knee_bent = True
                break
    if knee_bent:
        signals.add("posture_crouch")

    # Reaching high check (wrist well above shoulder)
    reach_high = False
    margin = max(12.0, torso_len * c.reach_margin_ratio)
    for sh, wr in ((l_sh, l_wr), (r_sh, r_wr)):
        if sh and wr and wr[1] < (sh[1] - margin):
            reach_high = True
            break
    if reach_high:
        signals.add("posture_reach_high")

    # Climbing candidate (reaching high + knee bent)
    if reach_high and knee_bent:
        signals.add("posture_climb_candidate")

    return signals


class PostureTemporalValidator:
    """Confirms posture signals only after N consecutive frames per track_id."""

    def __init__(self, config: PostureConfig | None = None) -> None:
        self.config = config or PostureConfig()
        self._streaks: dict[int, dict[str, int]] = {}

    def update(self, track_id: int, raw_signals: set[str]) -> list[str]:
        track_map = self._streaks.setdefault(track_id, {})
        all_names = ("posture_crouch", "posture_bend", "posture_reach_high", "posture_climb_candidate")
        confirmed: list[str] = []
        for name in all_names:
            if name in raw_signals:
                track_map[name] = track_map.get(name, 0) + 1
            else:
                track_map[name] = 0
            if track_map[name] >= self.config.confirm_frames:
                confirmed.append(name)
        return confirmed


def register_posture_signals(registry: SignalRegistry) -> None:
    """Plug V2 posture indicators into the existing RiskEngine SignalRegistry."""
    weights = {
        "posture_crouch": 15,
        "posture_bend": 12,
        "posture_reach_high": 10,
        "posture_climb_candidate": 25,
    }
    for sig_name, weight in weights.items():
        def _make_fn(name: str, w: int):
            def _fn(ctx: dict, ts: str) -> SignalContribution | None:
                active = ctx.get("posture_signals", [])
                if name in active:
                    return SignalContribution(
                        name=name,
                        weight=w,
                        timestamp=ts,
                        detail=f"Behavioral posture indicator: {name}",
                    )
                return None
            return _fn
        registry.register(sig_name, _make_fn(sig_name, weight))