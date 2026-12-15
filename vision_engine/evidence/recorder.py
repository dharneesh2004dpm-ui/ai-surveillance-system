from __future__ import annotations

import logging
import shutil
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger("vision_engine.evidence.recorder")


class RollingFrameBuffer:
    """Bounded per-camera ring buffer holding pre-event frames."""

    def __init__(self, max_frames: int) -> None:
        self._max_frames = max(1, max_frames)
        self._buffer: deque[np.ndarray] = deque(maxlen=self._max_frames)
        self._lock = threading.Lock()

    def push(self, frame: np.ndarray) -> None:
        with self._lock:
            self._buffer.append(frame.copy())

    def snapshot_frames(self) -> list[np.ndarray]:
        with self._lock:
            return [f.copy() for f in self._buffer]


@dataclass
class _PendingClipJob:
    event_id: str
    camera_id: str
    clip_path: Path
    pre_frames: list[np.ndarray]
    post_frames: list[np.ndarray] = field(default_factory=list)
    end_monotonic: float = 0.0


class EvidenceRecorder:
    """Saves annotated JPEG snapshots and writes pre+post MP4 clips asynchronously."""

    def __init__(
        self,
        evidence_dir: Path,
        pre_event_seconds: float = 10.0,
        post_event_seconds: float = 15.0,
        fps: float = 15.0,
        max_storage_mb: int = 2048,
        retention_days: int = 7,
    ) -> None:
        self._evidence_dir = Path(evidence_dir)
        self._evidence_dir.mkdir(parents=True, exist_ok=True)
        self._pre_seconds = pre_event_seconds
        self._post_seconds = post_event_seconds
        self._fps = max(1.0, fps)
        self._max_storage_bytes = max_storage_mb * 1024 * 1024
        self._retention_days = retention_days

        self._buffers: dict[str, RollingFrameBuffer] = {}
        self._pending_clips: list[_PendingClipJob] = []
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="evidence-writer")

    def push_frame(self, camera_id: str, frame: np.ndarray, now_monotonic: float | None = None) -> None:
        """Push raw frame to camera's rolling buffer and any active post-event clip jobs."""
        now = now_monotonic if now_monotonic is not None else time.monotonic()

        with self._lock:
            buf = self._buffers.get(camera_id)
            if buf is None:
                max_frames = max(1, int(self._pre_seconds * self._fps))
                buf = RollingFrameBuffer(max_frames=max_frames)
                self._buffers[camera_id] = buf
        buf.push(frame)

        completed: list[_PendingClipJob] = []
        with self._lock:
            still_pending: list[_PendingClipJob] = []
            for job in self._pending_clips:
                if job.camera_id == camera_id:
                    job.post_frames.append(frame.copy())
                if now >= job.end_monotonic:
                    completed.append(job)
                else:
                    still_pending.append(job)
            self._pending_clips = still_pending

        for job in completed:
            self._submit_clip_write(job)

    def trigger_incident_evidence(
        self,
        event_id: str,
        camera_id: str,
        annotated_frame: np.ndarray,
        now_monotonic: float | None = None,
    ) -> tuple[Path | None, Path | None]:
        """Save annotated snapshot immediately and schedule pre+post MP4 clip writing."""
        now = now_monotonic if now_monotonic is not None else time.monotonic()
        self._enforce_storage_limits()

        snap_path = self._evidence_dir / f"{event_id}.jpg"
        clip_path = self._evidence_dir / f"{event_id}.mp4"

        saved_snap: Path | None = None
        try:
            ok = cv2.imwrite(str(snap_path), annotated_frame)
            if ok:
                saved_snap = snap_path
            else:
                logger.error("cv2.imwrite failed for snapshot '%s'.", snap_path)
        except OSError as exc:
            logger.error("Failed to write snapshot '%s': %s", snap_path, exc)

        with self._lock:
            buf = self._buffers.get(camera_id)
            pre_frames = buf.snapshot_frames() if buf is not None else [annotated_frame.copy()]

        job = _PendingClipJob(
            event_id=event_id,
            camera_id=camera_id,
            clip_path=clip_path,
            pre_frames=pre_frames,
            end_monotonic=now + self._post_seconds,
        )

        if self._post_seconds <= 0:
            self._submit_clip_write(job)
        else:
            with self._lock:
                self._pending_clips.append(job)

        return saved_snap, clip_path

    def _submit_clip_write(self, job: _PendingClipJob) -> None:
        self._executor.submit(self._write_mp4_clip, job)

    def _write_mp4_clip(self, job: _PendingClipJob) -> None:
        frames = job.pre_frames + job.post_frames
        if not frames:
            logger.warning("No frames available to write clip '%s'.", job.clip_path)
            return

        h, w = frames[0].shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(job.clip_path), fourcc, self._fps, (w, h))
        if not writer.isOpened():
            logger.error("Failed to open VideoWriter for '%s'.", job.clip_path)
            return

        try:
            for f in frames:
                if f.shape[:2] != (h, w):
                    f = cv2.resize(f, (w, h))
                writer.write(f)
            logger.info("Saved evidence clip '%s' (%d frames).", job.clip_path, len(frames))
        except Exception as exc:
            logger.error("Error writing clip '%s': %s", job.clip_path, exc)
        finally:
            writer.release()

    def _enforce_storage_limits(self) -> None:
        try:
            usage = shutil.disk_usage(self._evidence_dir)
            if usage.free < 100 * 1024 * 1024:  # < 100 MB free
                logger.warning("Low disk space (<100MB free); pruning oldest evidence files.")
                self._prune_oldest(target_bytes=self._max_storage_bytes // 2)
                return

            files = sorted(
                (p for p in self._evidence_dir.iterdir() if p.is_file()),
                key=lambda p: p.stat().st_mtime,
            )
            cutoff = datetime.now(timezone.utc) - timedelta(days=self._retention_days)
            total_bytes = 0
            for f in files:
                mtime = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
                if mtime < cutoff:
                    f.unlink(missing_ok=True)
                else:
                    total_bytes += f.stat().st_size

            if total_bytes > self._max_storage_bytes:
                self._prune_oldest(target_bytes=int(self._max_storage_bytes * 0.8))
        except OSError as exc:
            logger.warning("Storage enforcement check failed: %s", exc)

    def _prune_oldest(self, target_bytes: int) -> None:
        files = sorted(
            (p for p in self._evidence_dir.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
        )
        total = sum(f.stat().st_size for f in files)
        for f in files:
            if total <= target_bytes:
                break
            size = f.stat().st_size
            f.unlink(missing_ok=True)
            total -= size

    def shutdown(self) -> None:
        with self._lock:
            remaining = list(self._pending_clips)
            self._pending_clips.clear()
        for job in remaining:
            self._submit_clip_write(job)
        self._executor.shutdown(wait=True)