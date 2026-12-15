from __future__ import annotations

import logging
import math
import struct
import threading
import wave
from pathlib import Path

import pygame

logger = logging.getLogger("vision_engine.alerts.siren")


def ensure_default_siren_wav(path: Path) -> None:
    """Generate a clean 1.5s dual-tone alert WAV if no custom siren file exists."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    sample_rate = 22050
    duration_sec = 1.5
    n_samples = int(sample_rate * duration_sec)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            freq = 880.0 if int(t * 4) % 2 == 0 else 660.0
            val = int(16000 * math.sin(2.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))


class SirenPlayer:
    """Non-overlapping pygame siren controller that degrades safely if audio hardware is missing."""

    def __init__(
        self,
        sound_path: Path,
        enabled: bool = True,
        risk_threshold: int = 40,
    ) -> None:
        self._sound_path = Path(sound_path)
        self._enabled = enabled
        self._risk_threshold = risk_threshold
        self._muted = False
        self._audio_ready = False
        self._sound: pygame.mixer.Sound | None = None
        self._lock = threading.Lock()

        if self._enabled:
            self._init_audio()

    def _init_audio(self) -> None:
        try:
            ensure_default_siren_wav(self._sound_path)
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self._sound = pygame.mixer.Sound(str(self._sound_path))
            self._audio_ready = True
            logger.info("Siren audio initialized (%s).", self._sound_path)
        except Exception as exc:
            self._audio_ready = False
            self._sound = None
            logger.warning("Audio device unavailable; siren disabled safely (%s).", exc)

    @property
    def is_muted(self) -> bool:
        with self._lock:
            return self._muted

    @property
    def audio_ready(self) -> bool:
        return self._audio_ready

    def mute(self) -> None:
        with self._lock:
            self._muted = True
        self.stop()

    def unmute(self) -> None:
        with self._lock:
            self._muted = False

    def toggle_mute(self) -> bool:
        with self._lock:
            self._muted = not self._muted
            muted = self._muted
        if muted:
            self.stop()
        return muted

    def stop(self) -> None:
        if not self._audio_ready:
            return
        try:
            if self._sound is not None:
                self._sound.stop()
        except Exception as exc:
            logger.warning("Failed to stop siren: %s", exc)

    def trigger(self, risk_score: int) -> bool:
        """Play siren if enabled, unmuted, >= threshold, and not already playing."""
        with self._lock:
            if not self._enabled or self._muted or not self._audio_ready or self._sound is None:
                return False
            if risk_score < self._risk_threshold:
                return False

        try:
            if pygame.mixer.get_busy():
                return False
            self._sound.play(loops=2)
            return True
        except Exception as exc:
            logger.warning("Failed to play siren: %s", exc)
            return False

    def shutdown(self) -> None:
        self.stop()
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
        except Exception:
            pass
