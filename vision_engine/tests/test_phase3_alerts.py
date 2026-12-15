from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pygame
import pytest
import requests

from vision_engine.alerts.cooldown import CooldownManager
from vision_engine.alerts.outbox_queue import LocalEventQueue
from vision_engine.alerts.siren import SirenPlayer
from vision_engine.alerts.telegram_worker import TelegramAlertPayload, TelegramAlertWorker


def test_cooldown_suppresses_within_window_and_allows_after() -> None:
    now = [100.0]
    cm = CooldownManager(cooldown_seconds=30.0, clock=lambda: now[0])

    assert cm.allow_and_record("loitering", "cam0") is True
    assert cm.allow_and_record("loitering", "cam0") is False  # suppressed at t=100
    assert cm.allow_and_record("loitering", "cam1") is True   # different camera allowed

    now[0] = 129.0
    assert cm.allow_and_record("loitering", "cam0") is False
    now[0] = 130.0
    assert cm.allow_and_record("loitering", "cam0") is True


def test_siren_handles_missing_audio_device_safely(tmp_path: Path) -> None:
    with patch("pygame.mixer.init", side_effect=pygame.error("No audio device")):
        siren = SirenPlayer(sound_path=tmp_path / "siren.wav", enabled=True, risk_threshold=40)
        assert siren.audio_ready is False
        assert siren.trigger(90) is False  # must not crash


def test_siren_threshold_mute_and_no_overlap(tmp_path: Path) -> None:
    mock_sound = MagicMock()
    with patch("pygame.mixer.get_init", return_value=(22050, -16, 1)), \
         patch("pygame.mixer.Sound", return_value=mock_sound), \
         patch("pygame.mixer.get_busy", side_effect=[False, True]):
        siren = SirenPlayer(sound_path=tmp_path / "siren.wav", enabled=True, risk_threshold=50)
        assert siren.trigger(30) is False  # below threshold
        assert siren.trigger(60) is True   # plays
        assert siren.trigger(60) is False  # suppressed because busy (no overlap)

        siren.mute()
        assert siren.is_muted is True
        mock_sound.stop.assert_called()


def test_telegram_worker_sends_with_retry_and_respects_cooldown(tmp_path: Path) -> None:
    snap = tmp_path / "snap.jpg"
    snap.write_bytes(b"fake-jpeg")
    cm = CooldownManager(cooldown_seconds=30.0, clock=lambda: 100.0)
    worker = TelegramAlertWorker(
        bot_token="123:FAKE_TOKEN",
        chat_id="999",
        cooldown_manager=cm,
        enabled=True,
        max_retries=2,
        retry_base_sec=0.01,
    )

    ok_resp = MagicMock(status_code=200)
    with patch("requests.post", side_effect=[requests.ConnectionError("net down"), ok_resp]) as mock_post:
        worker.start()
        p1 = TelegramAlertPayload(
            event_id="inc_1",
            camera_id="0",
            camera_name="Webcam",
            threat_type="loitering",
            timestamp_iso="2026-12-15T12:00:00Z",
            risk_score=50,
            risk_level="Medium",
            summary="Test",
            snapshot_path=snap,
        )
        p2 = TelegramAlertPayload(
            event_id="inc_2",
            camera_id="0",
            camera_name="Webcam",
            threat_type="loitering",
            timestamp_iso="2026-12-15T12:00:05Z",
            risk_score=50,
            risk_level="Medium",
            summary="Duplicate",
            snapshot_path=snap,
        )
        assert worker.enqueue(p1) == "queued"
        assert worker.enqueue(p2) == "suppressed"
        worker.shutdown(timeout=2.0)

        assert worker.get_status("inc_1") == "sent"
        assert worker.get_status("inc_2") == "suppressed"
        assert mock_post.call_count == 2


def test_local_outbox_queue_enqueue_and_mark_sent(tmp_path: Path) -> None:
    q = LocalEventQueue(db_path=tmp_path / "outbox.sqlite3", max_rows=5)
    q.enqueue("inc_a", {"risk_score": 45})
    q.enqueue("inc_b", {"risk_score": 60})
    assert q.count_pending() == 2

    pending = q.fetch_pending()
    assert len(pending) == 2
    q.mark_sent("inc_a")
    assert q.count_pending() == 1
