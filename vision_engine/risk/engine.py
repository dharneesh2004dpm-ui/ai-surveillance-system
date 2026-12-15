from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable


@dataclass(frozen=True)
class SignalContribution:
    name: str
    weight: int
    timestamp: str
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "weight": self.weight,
            "timestamp": self.timestamp,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class RiskAssessment:
    risk_score: int
    risk_level: str
    contributing_signals: tuple[SignalContribution, ...]


SignalFn = Callable[[dict[str, Any], str], SignalContribution | None]


class SignalRegistry:
    """Registry allowing V1 and V2 behavioral signals to plug in without modifying RiskEngine."""

    def __init__(self) -> None:
        self._signals: dict[str, SignalFn] = {}

    def register(self, name: str, fn: SignalFn) -> None:
        if name in self._signals:
            raise ValueError(f"Signal '{name}' is already registered.")
        self._signals[name] = fn

    def evaluate_all(self, context: dict[str, Any], timestamp_iso: str) -> list[SignalContribution]:
        results: list[SignalContribution] = []
        seen_names: set[str] = set()
        for name, fn in self._signals.items():
            if name in seen_names:
                continue
            contribution = fn(context, timestamp_iso)
            if contribution is not None:
                seen_names.add(name)
                results.append(contribution)
        return results


def _eval_zone_entry(ctx: dict[str, Any], ts: str) -> SignalContribution | None:
    if ctx.get("zone_id"):
        return SignalContribution(
            name="zone_entry",
            weight=25,
            timestamp=ts,
            detail=f"Entered {ctx.get('zone_name', 'restricted zone')}",
        )
    return None


def _eval_dwell(ctx: dict[str, Any], ts: str) -> SignalContribution | None:
    dwell = float(ctx.get("dwell_seconds", 0.0))
    if dwell >= 15.0:
        return SignalContribution(name="dwell", weight=35, timestamp=ts, detail=f"Dwell {dwell:.1f}s")
    if dwell >= 5.0:
        return SignalContribution(name="dwell", weight=20, timestamp=ts, detail=f"Dwell {dwell:.1f}s")
    return None


def _eval_repeat_entry(ctx: dict[str, Any], ts: str) -> SignalContribution | None:
    entries = int(ctx.get("entry_count", 1))
    if entries >= 2:
        return SignalContribution(
            name="repeat_entry",
            weight=20,
            timestamp=ts,
            detail=f"Re-entry count: {entries}",
        )
    return None


def create_default_registry() -> SignalRegistry:
    registry = SignalRegistry()
    registry.register("zone_entry", _eval_zone_entry)
    registry.register("dwell", _eval_dwell)
    registry.register("repeat_entry", _eval_repeat_entry)
    return registry


class RiskEngine:
    """Computes rule-based risk score (0-100) and level from unique registered signals."""

    def __init__(self, registry: SignalRegistry | None = None) -> None:
        self.registry = registry or create_default_registry()

    @staticmethod
    def classify_level(score: int) -> str:
        if score >= 80:
            return "Critical"
        if score >= 60:
            return "High"
        if score >= 30:
            return "Medium"
        return "Low"

    def assess(self, context: dict[str, Any], timestamp_iso: str | None = None) -> RiskAssessment:
        ts = timestamp_iso or datetime.now(timezone.utc).isoformat()
        contributions = self.registry.evaluate_all(context, ts)
        raw_score = sum(c.weight for c in contributions)
        clamped_score = max(0, min(100, raw_score))
        return RiskAssessment(
            risk_score=clamped_score,
            risk_level=self.classify_level(clamped_score),
            contributing_signals=tuple(contributions),
        )