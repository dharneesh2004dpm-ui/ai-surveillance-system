from __future__ import annotations

import logging
import platform
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Literal

import cv2
import numpy as np

from vision_engine.utils.security import sanitize_url

logger = logging.getLogger("vision_engine.camera.manager")


class CameraStatus(str, Enum):
    ONLINE = "online"
    RECONNECTING = "reconnecting"
    OFFLINE = "offline"


@dataclass(frozen=True)
class CameraConfig:
    camera_id: str
    name: str
    location: str
    camera_type: Literal["webcam", "http", "rtsp"]
    source: str | int
    target_fps: float = 15.0
    enabled: bool = True
    reconnect_base_sec: float = 1.0
    reconnect_max_sec: float = 30.0


class CameraStreamThread:
    """Dedicated capture thread keeping only the latest frame (bounded memory)."""

    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self._lock = threading.Lock()
        self._latest_frame: np.ndarray | None = None
        self._latest_ts: float = 0.0
        self._capture_fps: float = 0.0
        self._status: CameraStatus = CameraStatus.OFFLINE
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def status(self) -> CameraStatus:
        with self._lock:
            return self._status

    @property
    def capture_fps(self) -> float:
        with self._lock:
            return self._capture_fps

    def get_latest_frame(self) -> tuple[np.ndarray | None, float]:
        """Return a copy of the latest frame and its monotonic timestamp."""
        with self._lock:
            if self._latest_frame is None:
                return None, 0.0
            return self._latest_frame.copy(), self._latest_ts

    def start(self) -> None:
        if not self.config.enabled:
            logger.info("Camera '%s' is disabled; skipping start.", self.config.camera_id)
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name=f"cam-{self.config.camera_id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        with self._lock:
            self._status = CameraStatus.OFFLINE

    def _open_capture(self) -> cv2.VideoCapture:
        source = self.config.source
        if self.config.camera_type == "webcam":
            idx = int(source)
            backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
            cap = cv2.VideoCapture(idx, backend)
            if not cap.isOpened() and backend != cv2.CAP_ANY:
                cap = cv2.VideoCapture(idx, cv2.CAP_ANY)
            return cap

        cap = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _set_status(self, status: CameraStatus) -> None:
        with self._lock:
            self._status = status

    def _capture_loop(self) -> None:
        safe_src = sanitize_url(str(self.config.source))
        backoff = self.config.reconnect_base_sec
        cap: cv2.VideoCapture | None = None
        prev_ts = time.perf_counter()

        try:
            while not self._stop_event.is_set():
                if cap is None or not cap.isOpened():
                    self._set_status(CameraStatus.RECONNECTING)
                    logger.info("Connecting camera '%s' (%s)...", self.config.camera_id, safe_src)
                    cap = self._open_capture()
                    if not cap.isOpened():
                        logger.warning(
                            "Camera '%s' failed to open (%s). Retrying in %.1fs.",
                            self.config.camera_id,
                            safe_src,
                            backoff,
                        )
                        cap.release()
                        cap = None
                        self._stop_event.wait(backoff)
                        backoff = min(backoff * 2.0, self.config.reconnect_max_sec)
                        continue

                    self._set_status(CameraStatus.ONLINE)
                    backoff = self.config.reconnect_base_sec
                    logger.info("Camera '%s' is ONLINE.", self.config.camera_id)

                ok, frame = cap.read()
                if not ok or frame is None:
                    logger.warning("Frame read failed on camera '%s'; reconnecting.", self.config.camera_id)
                    cap.release()
                    cap = None
                    self._set_status(CameraStatus.RECONNECTING)
                    self._stop_event.wait(0.5)
                    continue

                now = time.perf_counter()
                dt = max(now - prev_ts, 1e-6)
                prev_ts = now
                inst_fps = 1.0 / dt

                with self._lock:
                    self._latest_frame = frame
                    self._latest_ts = now
                    self._capture_fps = (
                        0.9 * self._capture_fps + 0.1 * inst_fps if self._capture_fps > 0 else inst_fps
                    )
                    self._status = CameraStatus.ONLINE
        except Exception as exc:
            logger.exception("Unexpected error in camera '%s': %s", self.config.camera_id, exc)
            self._set_status(CameraStatus.OFFLINE)
        finally:
            if cap is not None:
                cap.release()
            self._set_status(CameraStatus.OFFLINE)


class CameraManager:
    """Manages multiple independent CameraStreamThread instances."""

    def __init__(self) -> None:
        self._streams: dict[str, CameraStreamThread] = {}

    def add_camera(self, config: CameraConfig) -> None:
        if config.camera_id in self._streams:
            self._streams[config.camera_id].stop()
        stream = CameraStreamThread(config)
        self._streams[config.camera_id] = stream
        stream.start()

    def get_frame(self, camera_id: str) -> tuple[np.ndarray | None, float]:
        stream = self._streams.get(camera_id)
        if stream is None:
            return None, 0.0
        return stream.get_latest_frame()

    def get_health(self) -> dict[str, dict[str, object]]:
        return {
            cam_id: {
                "name": stream.config.name,
                "status": stream.status.value,
                "capture_fps": round(stream.capture_fps, 2),
                "enabled": stream.config.enabled,
            }
            for cam_id, stream in self._streams.items()
        }

    def stop_all(self) -> None:
        for stream in self._streams.values():
            stream.stop()