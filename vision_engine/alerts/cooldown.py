from __future__ import annotations

import threading
import time
from typing import Callable


class CooldownManager:
    """Thread-safe per-(event_type, camera_id) alert suppression."""

    def __init__(
        self,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._cooldown_sec = max(0.0, cooldown_seconds)
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._last_sent: dict[tuple[str, str], float] = {}

    def allow_and_record(self, event_type: str, camera_id: str) -> bool:
        """Return True and record timestamp if outside cooldown; False if suppressed."""
        now = self._clock()
        key = (event_type, camera_id)
        with self._lock:
            prev = self._last_sent.get(key)
            if prev is not None and (now - prev) < self._cooldown_sec:
                return False
            self._last_sent[key] = now
            return True

    def remaining_seconds(self, event_type: str, camera_id: str) -> float:
        now = self._clock()
        key = (event_type, camera_id)
        with self._lock:
            prev = self._last_sent.get(key)
            if prev is None:
                return 0.0
            return max(0.0, self._cooldown_sec - (now - prev))
