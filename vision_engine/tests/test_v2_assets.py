from __future__ import annotations

from vision_engine.behavior.assets import (
    AssetConfig,
    AssetDetection,
    AssetStatus,
    ProtectedAssetMonitor,
    register_asset_signals,
)
from vision_engine.risk.engine import RiskEngine, create_default_registry


def test_asset_occlusion_does_not_trigger_missing_immediately() -> None:
    mon = ProtectedAssetMonitor(AssetConfig(missing_grace_sec=5.0, occlusion_grace_sec=3.0))
    mon.register_asset("a1", "My Bike", "motorcycle", (100, 100, 200, 200), now=0.0)

    # Person overlaps the bike -> Temporarily Occluded (NO alert!)
    person = [AssetDetection((90, 90, 220, 260), 0.9, "person")]
    assert mon.update(person, now=2.0) == []
    assert mon.assets[0].status == AssetStatus.TEMPORARILY_OCCLUDED
    assert mon.update(person, now=10.0) == []
    assert mon.assets[0].status == AssetStatus.TEMPORARILY_OCCLUDED


def test_asset_movement_and_restore() -> None:
    mon = ProtectedAssetMonitor()
    mon.register_asset("a1", "Laptop", "laptop", (100, 100, 250, 220), now=0.0)

    moved = [AssetDetection((320, 100, 470, 220), 0.85, "laptop")]
    alerts = mon.update(moved, now=1.0)
    assert len(alerts) == 1
    assert alerts[0][1] == "asset_movement"
    assert mon.assets[0].status == AssetStatus.MOVEMENT_DETECTED

    back = [AssetDetection((100, 100, 250, 220), 0.9, "laptop")]
    assert mon.update(back, now=2.0) == []
    assert mon.assets[0].status == AssetStatus.RESTORED


def test_asset_missing_candidate_after_grace_and_risk_registry() -> None:
    mon = ProtectedAssetMonitor(AssetConfig(missing_grace_sec=5.0, occlusion_grace_sec=2.0))
    mon.register_asset("a1", "Phone", "cell phone", (50, 50, 120, 160), now=0.0)

    assert mon.update([], now=1.0) == []
    assert mon.assets[0].status == AssetStatus.TEMPORARILY_OCCLUDED

    alerts = mon.update([], now=6.5)
    assert len(alerts) == 1
    assert alerts[0][1] == "asset_missing_candidate"
    assert mon.assets[0].status == AssetStatus.MISSING_CANDIDATE

    reg = create_default_registry()
    register_asset_signals(reg)
    engine = RiskEngine(registry=reg)
    res = engine.assess({"asset_signals": ["asset_missing_candidate"]})
    assert res.risk_score == 35
    assert res.risk_level == "Medium"