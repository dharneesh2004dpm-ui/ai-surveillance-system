from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

import requests

from vision_engine.alerts.outbox_queue import LocalEventQueue
from vision_engine.behavior.zones import RestrictedZone

logger = logging.getLogger("vision_engine.api_client")


class DjangoSyncWorker:
    def __init__(
        self,
        api_base_url: str,
        service_token: str,
        outbox: LocalEventQueue,
        enabled: bool = True,
        poll_interval_sec: float = 5.0,
    ) -> None:
        self._base_url = api_base_url.rstrip("/")
        self._token = service_token
        self._outbox = outbox
        self._enabled = enabled and bool(api_base_url) and bool(service_token)
        self._poll_interval = poll_interval_sec
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._remote_armed: bool = True
        self._remote_zones: list[RestrictedZone] | None = None
        self._health_payload: dict[str, Any] = {}

    @property
    def is_armed(self) -> bool:
        with self._lock:
            return self._remote_armed

    def get_remote_zones(self) -> list[RestrictedZone] | None:
        with self._lock:
            return list(self._remote_zones) if self._remote_zones is not None else None

    def update_health_snapshot(self, health: dict[str, Any]) -> None:
        with self._lock:
            self._health_payload = health

    def start(self) -> None:
        if not self._enabled:
            logger.info("Django sync disabled or unconfigured.")
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._sync_loop, name="django-sync", daemon=True)
        self._thread.start()

    def _headers(self) -> dict[str, str]:
        return {"X-Engine-Token": self._token}

    def _post_event(self, event_id: str, payload: dict[str, Any]) -> bool:
        data = {
            "external_event_id": event_id,
            "camera_key": str(payload.get("camera_id", "0")),
            "threat_type": payload.get("threat_type", "Candidate Event"),
            "timestamp": payload.get("timestamp"),
            "confidence": str(payload.get("confidence", 0.0)),
            "risk_score": str(payload.get("risk_score", 0)),
            "description": payload.get("description", ""),
            "contributing_signals": json.dumps(payload.get("contributing_signals", [])),
        }

        files = {}
        opened_files = []
        try:
            img_path = payload.get("image_path")
            if img_path and Path(img_path).exists():
                f_img = Path(img_path).open("rb")
                opened_files.append(f_img)
                files["image"] = (Path(img_path).name, f_img, "image/jpeg")

            vid_path = payload.get("video_path")
            if vid_path and Path(vid_path).exists() and Path(vid_path).stat().st_size > 0:
                f_vid = Path(vid_path).open("rb")
                opened_files.append(f_vid)
                files["video_clip"] = (Path(vid_path).name, f_vid, "video/mp4")

            resp = requests.post(
                f"{self._base_url}/api/alerts/",
                headers=self._headers(),
                data=data,
                files=files or None,
                timeout=10,
            )
            if resp.status_code not in (200, 201):
                logger.warning("Django POST /api/alerts/ returned %d: %s", resp.status_code, resp.text[:200])
            return resp.status_code in (200, 201)
        except requests.RequestException as exc:
            logger.debug("Django unreachable for %s: %s", event_id, type(exc).__name__)
            return False
        finally:
            for f in opened_files:
                f.close()

    def _poll_remote_state(self) -> None:
        try:
            cfg_resp = requests.get(f"{self._base_url}/api/config/", headers=self._headers(), timeout=5)
            if cfg_resp.status_code == 200:
                armed = bool(cfg_resp.json().get("effective_armed", True))
                with self._lock:
                    self._remote_armed = armed

            z_resp = requests.get(f"{self._base_url}/api/zones/?enabled=true", headers=self._headers(), timeout=5)
            if z_resp.status_code == 200:
                items = z_resp.json().get("results", z_resp.json())
                parsed = [
                    RestrictedZone(
                        zone_id=f"db-{z['id']}",
                        zone_name=str(z["zone_name"]),
                        polygon=tuple((float(p[0]), float(p[1])) for p in z["polygon_coordinates"]),
                        observe_threshold_sec=max(1.0, float(z["dwell_threshold"]) - 2.0),
                        loiter_threshold_sec=float(z["dwell_threshold"]),
                        enabled=bool(z["enabled"]),
                    )
                    for z in items
                    if len(z.get("polygon_coordinates", [])) >= 3
                ]
                with self._lock:
                    self._remote_zones = parsed

            with self._lock:
                hb = dict(self._health_payload)
            if hb:
                requests.post(f"{self._base_url}/api/cameras/heartbeat/", headers=self._headers(), json=hb, timeout=5)
        except requests.RequestException:
            pass

    def _sync_loop(self) -> None:
        while not self._stop_event.is_set():
            self._poll_remote_state()
            pending = self._outbox.fetch_pending(limit=10)
            for item in pending:
                if self._stop_event.is_set():
                    break
                if self._post_event(item["event_id"], item["payload"]):
                    self._outbox.mark_sent(item["event_id"])
                    logger.info("Synced incident %s to Django backend.", item["event_id"])
            self._stop_event.wait(self._poll_interval)

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)