from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch
import numpy as np

from vision_engine.alerts.cooldown import CooldownManager
from vision_engine.alerts.outbox_queue import LocalEventQueue
from vision_engine.alerts.telegram_worker import TelegramAlertPayload, TelegramAlertWorker
from vision_engine.api_client.django_client import DjangoSyncWorker
from vision_engine.behavior.dwell import DwellStateMachine
from vision_engine.behavior.zones import RestrictedZone
from vision_engine.detectors.base import Detection
from vision_engine.evidence.recorder import EvidenceRecorder
from vision_engine.risk.engine import RiskEngine


def test_full_v1_incident_pipeline_e2e(tmp_path: Path) -> None:
    zone = RestrictedZone("z1", "Gate", ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)))
    dwell_sm = DwellStateMachine(grace_period_sec=2.0)
    risk_engine = RiskEngine()
    recorder = EvidenceRecorder(evidence_dir=tmp_path, pre_event_seconds=0.2, post_event_seconds=0.0, fps=10.0)
    outbox = LocalEventQueue(db_path=tmp_path / "outbox.sqlite3")
    cm = CooldownManager(cooldown_seconds=30.0, clock=lambda: 100.0)
    tg = TelegramAlertWorker("123:TOKEN", "999", cm, enabled=True, max_retries=1)

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    det = [Detection(bbox_xyxy=(250, 120, 380, 360), confidence=0.9, class_id=0, class_name="person", track_id=42)]

    recorder.push_frame("0", frame, now_monotonic=0.0)
    assert dwell_sm.update("0", [zone], det, 640, 480, now=0.0) == []
    events = dwell_sm.update("0", [zone], det, 640, 480, now=5.5)
    assert len(events) == 1

    ev = events[0]
    assessment = risk_engine.assess({"zone_id": ev.zone_id, "zone_name": ev.zone_name, "dwell_seconds": ev.dwell_seconds, "entry_count": ev.entry_count})
    snap, clip = recorder.trigger_incident_evidence("inc_e2e", "0", frame, now_monotonic=5.5)
    recorder.shutdown()

    payload = {
        "camera_id": "0",
        "threat_type": "Restricted Zone Loitering Candidate",
        "timestamp": "2026-12-15T12:00:00Z",
        "confidence": ev.confidence,
        "risk_score": assessment.risk_score,
        "description": "E2E test",
        "image_path": str(snap),
        "video_path": str(clip),
        "contributing_signals": [s.to_dict() for s in assessment.contributing_signals],
    }
    outbox.enqueue("inc_e2e", payload)
    assert outbox.count_pending() == 1

    with patch("requests.post", return_value=MagicMock(status_code=200)):
        tg.start()
        assert tg.enqueue(TelegramAlertPayload("inc_e2e", "0", "Cam0", "Loitering", "2026-12-15T12:00:00Z", assessment.risk_score, assessment.risk_level, "E2E", snap)) == "queued"
        tg.shutdown(timeout=2.0)
        assert tg.get_status("inc_e2e") == "sent"

        sync = DjangoSyncWorker("http://127.0.0.1:8000", "tok", outbox, enabled=True)
        assert sync._post_event("inc_e2e", payload) is True