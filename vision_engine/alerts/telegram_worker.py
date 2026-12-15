from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from vision_engine.alerts.cooldown import CooldownManager

logger = logging.getLogger("vision_engine.alerts.telegram")


@dataclass(frozen=True)
class TelegramAlertPayload:
    event_id: str
    camera_id: str
    camera_name: str
    threat_type: str
    timestamp_iso: str
    risk_score: int
    risk_level: str
    summary: str
    snapshot_path: Path | None = None
    dashboard_url: str = "http://127.0.0.1:5173"


class TelegramAlertWorker:
    """Non-blocking Telegram alert sender with cooldown suppression and exponential backoff."""

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        cooldown_manager: CooldownManager,
        enabled: bool = True,
        max_retries: int = 3,
        retry_base_sec: float = 1.0,
    ) -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._cooldown = cooldown_manager
        self._enabled = enabled
        self._max_retries = max_retries
        self._retry_base_sec = retry_base_sec

        self._queue: queue.Queue[TelegramAlertPayload | None] = queue.Queue(maxsize=200)
        self._status_lock = threading.Lock()
        self._delivery_status: dict[str, str] = {}
        self._thread: threading.Thread | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self._enabled and self._bot_token and self._chat_id)

    def get_status(self, event_id: str) -> str | None:
        with self._status_lock:
            return self._delivery_status.get(event_id)

    def _set_status(self, event_id: str, status: str) -> None:
        with self._status_lock:
            self._delivery_status[event_id] = status

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._worker_loop, name="telegram-worker", daemon=True)
        self._thread.start()

    def enqueue(self, payload: TelegramAlertPayload) -> str:
        """Apply cooldown check and enqueue non-blockingly. Returns initial status."""
        if not self._cooldown.allow_and_record(payload.threat_type, payload.camera_id):
            self._set_status(payload.event_id, "suppressed")
            logger.info(
                "Telegram alert suppressed by cooldown for (%s, cam=%s).",
                payload.threat_type,
                payload.camera_id,
            )
            return "suppressed"

        if not self.is_configured:
            self._set_status(payload.event_id, "unconfigured")
            logger.info("Telegram not configured; skipping send for %s.", payload.event_id)
            return "unconfigured"

        try:
            self._queue.put_nowait(payload)
            self._set_status(payload.event_id, "queued")
            return "queued"
        except queue.Full:
            self._set_status(payload.event_id, "dropped_queue_full")
            logger.warning("Telegram queue full; dropped alert %s.", payload.event_id)
            return "dropped_queue_full"

    @staticmethod
    def _format_caption(p: TelegramAlertPayload) -> str:
        return (
            f"Candidate Event: {p.threat_type}\n"
            f"Camera: {p.camera_name} ({p.camera_id})\n"
            f"Time: {p.timestamp_iso}\n"
            f"Risk: {p.risk_score}/100 ({p.risk_level})\n"
            f"Summary: {p.summary}\n"
            f"Review: {p.dashboard_url}/incidents/{p.event_id}"
        )

    def _send_once(self, payload: TelegramAlertPayload) -> bool:
        caption = self._format_caption(payload)
        base_url = f"https://api.telegram.org/bot{self._bot_token}"

        if payload.snapshot_path is not None and payload.snapshot_path.exists():
            with payload.snapshot_path.open("rb") as photo_file:
                resp = requests.post(
                    f"{base_url}/sendPhoto",
                    data={"chat_id": self._chat_id, "caption": caption[:1024]},
                    files={"photo": photo_file},
                    timeout=10,
                )
        else:
            resp = requests.post(
                f"{base_url}/sendMessage",
                data={"chat_id": self._chat_id, "text": caption},
                timeout=10,
            )

        if resp.status_code == 200:
            return True
        logger.warning("Telegram API returned HTTP %d for %s.", resp.status_code, payload.event_id)
        return False

    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                break

            sent = False
            delay = self._retry_base_sec
            for attempt in range(1, self._max_retries + 1):
                try:
                    if self._send_once(item):
                        sent = True
                        break
                except requests.RequestException as exc:
                    logger.warning(
                        "Telegram network error (attempt %d/%d) for %s: %s",
                        attempt,
                        self._max_retries,
                        item.event_id,
                        type(exc).__name__,
                    )
                if attempt < self._max_retries:
                    time.sleep(delay)
                    delay *= 2.0

            self._set_status(item.event_id, "sent" if sent else "failed")
            if sent:
                logger.info("Telegram alert sent for %s.", item.event_id)
            else:
                logger.error("Telegram alert failed after retries for %s.", item.event_id)
            self._queue.task_done()

    def shutdown(self, timeout: float = 5.0) -> None:
        if self._thread is not None and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout=timeout)
