from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from vision_engine.risk.engine import SignalContribution, SignalRegistry


@dataclass(frozen=True)
class TamperingConfig:
    dark_brightness_threshold: float = 22.0
    brightness_drop_ratio: float = 0.55
    obstruction_std_threshold: float = 10.0
    blur_laplacian_threshold: float = 35.0
    frozen_diff_threshold: float = 0.6
    shift_diff_threshold: float = 38.0
    confirm_frames: int = 8
    frozen_confirm_frames: int = 20
    baseline_alpha: float = 0.02


class CameraTamperingDetector:
    """Detects camera obstruction, sudden darkness, blur, frozen frames, and angle shifts."""

    def __init__(self, config: TamperingConfig | None = None) -> None:
        self.config = config or TamperingConfig()
        self._baseline_gray: np.ndarray | None = None
        self._baseline_brightness: float | None = None
        self._prev_gray: np.ndarray | None = None
        self._streaks: dict[str, int] = {}

    def _preprocess(self, frame: np.ndarray) -> np.ndarray:
        small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    def reset_baseline(self) -> None:
        self._baseline_gray = None
        self._baseline_brightness = None
        self._prev_gray = None
        self._streaks.clear()

    def update(self, frame: np.ndarray) -> list[str]:
        """Inspect one BGR frame and return temporally confirmed tampering signal names."""
        if frame is None or frame.size == 0:
            return []

        gray = self._preprocess(frame)
        brightness = float(np.mean(gray))
        std_dev = float(np.std(gray))
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        if self._baseline_gray is None or self._baseline_brightness is None:
            self._baseline_gray = gray.astype(np.float32)
            self._baseline_brightness = brightness
            self._prev_gray = gray
            return []

        raw: set[str] = set()

        # 1. Sudden darkness or uniform obstruction (hand/cloth over lens)
        sudden_dark = (
            brightness < self.config.dark_brightness_threshold
            and self._baseline_brightness > self.config.dark_brightness_threshold * 1.5
        )
        big_drop = (
            self._baseline_brightness > 30.0
            and (self._baseline_brightness - brightness) / self._baseline_brightness
            >= self.config.brightness_drop_ratio
        )
        if sudden_dark or big_drop or std_dev < self.config.obstruction_std_threshold:
            raw.add("tamper_obstruction_or_dark")

        # 2. Defocus / spray blur (skip if already completely dark/flat)
        if "tamper_obstruction_or_dark" not in raw and lap_var < self.config.blur_laplacian_threshold:
            raw.add("tamper_blur")

        # 3. Frozen frame check
        if self._prev_gray is not None:
            frame_diff = float(np.mean(cv2.absdiff(gray, self._prev_gray)))
            if frame_diff < self.config.frozen_diff_threshold:
                raw.add("tamper_frozen_frame")

        # 4. Unexpected camera shift against baseline
        baseline_u8 = np.clip(self._baseline_gray, 0, 255).astype(np.uint8)
        shift_diff = float(np.mean(cv2.absdiff(gray, baseline_u8)))
        if "tamper_obstruction_or_dark" not in raw and shift_diff > self.config.shift_diff_threshold:
            raw.add("tamper_camera_shift")

        # Temporal confirmation
        thresholds = {
            "tamper_obstruction_or_dark": self.config.confirm_frames,
            "tamper_blur": self.config.confirm_frames,
            "tamper_camera_shift": self.config.confirm_frames,
            "tamper_frozen_frame": self.config.frozen_confirm_frames,
        }
        confirmed: list[str] = []
        for name, needed in thresholds.items():
            if name in raw:
                self._streaks[name] = self._streaks.get(name, 0) + 1
            else:
                self._streaks[name] = 0
            if self._streaks[name] >= needed:
                confirmed.append(name)

        # Update baseline slowly only on clean frames (adapts to normal day->evening lighting)
        if not raw:
            a = self.config.baseline_alpha
            self._baseline_gray = (1.0 - a) * self._baseline_gray + a * gray.astype(np.float32)
            self._baseline_brightness = (1.0 - a) * self._baseline_brightness + a * brightness

        self._prev_gray = gray
        return confirmed


def register_tampering_signals(registry: SignalRegistry) -> None:
    """Plug V2 tampering signals into the existing RiskEngine SignalRegistry."""
    weights = {
        "tamper_obstruction_or_dark": 40,
        "tamper_blur": 25,
        "tamper_frozen_frame": 35,
        "tamper_camera_shift": 30,
    }
    for sig_name, weight in weights.items():
        def _make_fn(name: str, w: int):
            def _fn(ctx: dict, ts: str) -> SignalContribution | None:
                if name in ctx.get("tampering_signals", []):
                    return SignalContribution(
                        name=name,
                        weight=w,
                        timestamp=ts,
                        detail=f"Camera integrity signal: {name}",
                    )
                return None
            return _fn
        registry.register(sig_name, _make_fn(sig_name, weight))