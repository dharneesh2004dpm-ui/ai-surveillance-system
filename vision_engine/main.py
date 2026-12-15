from __future__ import annotations

import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2

from vision_engine.behavior.dwell import DwellState, DwellStateMachine
from vision_engine.behavior.zones import RestrictedZone, draw_zones, load_zones_config
from vision_engine.camera.manager import CameraConfig, CameraManager
from vision_engine.config.settings import load_settings
from vision_engine.detectors.base import Detection
from vision_engine.detectors.yolo_detector import YOLOPersonDetector
from vision_engine.evidence.recorder import EvidenceRecorder
from vision_engine.risk.engine import RiskEngine
from vision_engine.streaming.mjpeg_server import MJPEGPreviewServer
from vision_engine.utils.logging_config import setup_logging


def _draw_detections_and_hud(
    frame,
    camera_id: str,
    zones: list[RestrictedZone],
    detections: list[Detection],
    dwell_sm: DwellStateMachine,
    capture_fps: float,
    inference_fps: float,
    device: str,
) -> None:
    draw_zones(frame, zones)

    for det in detections:
        x1, y1, x2, y2 = det.bbox_xyxy
        state = DwellState.OUTSIDE
        if det.track_id is not None:
            for z in zones:
                z_state = dwell_sm.get_state(camera_id, z.zone_id, det.track_id)
                if z_state == DwellState.LOITERING_CANDIDATE:
                    state = z_state
                    break
                if z_state == DwellState.OBSERVING:
                    state = z_state

        color = (0, 220, 120)
        if state == DwellState.OBSERVING:
            color = (0, 200, 255)
        elif state == DwellState.LOITERING_CANDIDATE:
            color = (0, 60, 255)

        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        tid_text = f"ID:{det.track_id}" if det.track_id is not None else "ID:?"
        label = f"{tid_text} {det.confidence:.2f} [{state.value}]"
        cv2.putText(
            frame,
            label,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            color,
            2,
            cv2.LINE_AA,
        )

    hud = (
        f"Cam:{camera_id} | {device.upper()} | Cap:{capture_fps:.1f} FPS | "
        f"Inf:{inference_fps:.1f} FPS | Tracks:{len(detections)}"
    )
    cv2.rectangle(frame, (8, 8), (min(frame.shape[1] - 8, 760), 38), (15, 15, 20), -1)
    cv2.putText(frame, hud, (16, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (240, 240, 240), 1, cv2.LINE_AA)


def main() -> int:
    settings = load_settings()
    logger = setup_logging(level=settings.log_level, log_file=Path("logs/vision_engine.log"))
    logger.info("Starting Phase 2 Vision Engine Core...")

    cam_id = str(settings.camera_index)
    zones_by_cam = load_zones_config(settings.zones_config_path)
    zones = zones_by_cam.get(cam_id, [])

    detector = YOLOPersonDetector(
        model_path=settings.model_path,
        imgsz=settings.imgsz,
        confidence=settings.confidence,
        device=settings.device,
    )
    dwell_sm = DwellStateMachine(grace_period_sec=settings.track_loss_grace_sec)
    risk_engine = RiskEngine()
    evidence = EvidenceRecorder(
        evidence_dir=settings.evidence_dir,
        pre_event_seconds=settings.pre_event_seconds,
        post_event_seconds=settings.post_event_seconds,
        fps=settings.evidence_fps,
        max_storage_mb=settings.max_storage_mb,
        retention_days=settings.retention_days,
    )

    cam_manager = CameraManager()
    cam_manager.add_camera(
        CameraConfig(
            camera_id=cam_id,
            name="Primary Webcam",
            location="Local Desk",
            camera_type="webcam",
            source=settings.camera_index,
            target_fps=settings.inference_fps,
        )
    )

    inference_fps = 0.0
    mjpeg_server = MJPEGPreviewServer(
        host=settings.mjpeg_host,
        port=settings.mjpeg_port,
        stream_token=settings.stream_token,
        health_provider=lambda: {
            "cameras": cam_manager.get_health(),
            "inference_fps": round(inference_fps, 2),
            "device": detector.active_device,
            "imgsz": detector.active_imgsz,
        },
    )
    mjpeg_server.start()

    min_inf_interval = 1.0 / settings.inference_fps
    last_inf_time = 0.0
    last_frame_ts = 0.0
    last_detections: list[Detection] = []
    window_name = "AI Surveillance - Phase 2 Core (Press Q or ESC to quit)"

    try:
        while True:
            frame, frame_ts = cam_manager.get_frame(cam_id)
            if frame is None or frame_ts == last_frame_ts:
                time.sleep(0.01)
                continue
            last_frame_ts = frame_ts

            now = time.monotonic()
            evidence.push_frame(cam_id, frame, now_monotonic=now)

            if (now - last_inf_time) >= min_inf_interval:
                inf_start = time.perf_counter()
                last_detections = detector.track(frame)
                inf_elapsed = max(time.perf_counter() - inf_start, 1e-6)
                inst_inf = 1.0 / inf_elapsed
                inference_fps = 0.9 * inference_fps + 0.1 * inst_inf if inference_fps > 0 else inst_inf
                last_inf_time = now

                h, w = frame.shape[:2]
                new_events = dwell_sm.update(cam_id, zones, last_detections, w, h, now=now)
                for ev in new_events:
                    ts_iso = datetime.now(timezone.utc).isoformat()
                    assessment = risk_engine.assess(
                        {
                            "zone_id": ev.zone_id,
                            "zone_name": ev.zone_name,
                            "dwell_seconds": ev.dwell_seconds,
                            "entry_count": ev.entry_count,
                        },
                        timestamp_iso=ts_iso,
                    )
                    event_id = f"inc_{uuid.uuid4().hex[:12]}"
                    annotated = frame.copy()
                    _draw_detections_and_hud(
                        annotated,
                        cam_id,
                        zones,
                        last_detections,
                        dwell_sm,
                        capture_fps=cam_manager.get_health()[cam_id]["capture_fps"],
                        inference_fps=inference_fps,
                        device=detector.active_device,
                    )
                    snap_path, clip_path = evidence.trigger_incident_evidence(
                        event_id=event_id,
                        camera_id=cam_id,
                        annotated_frame=annotated,
                        now_monotonic=now,
                    )
                    logger.warning(
                        "CANDIDATE EVENT %s | zone=%s | track_id=%d | dwell=%.1fs | risk=%d (%s) | snap=%s | clip=%s",
                        event_id,
                        ev.zone_name,
                        ev.track_id,
                        ev.dwell_seconds,
                        assessment.risk_score,
                        assessment.risk_level,
                        snap_path,
                        clip_path,
                    )

            display = frame.copy()
            cap_fps = float(cam_manager.get_health().get(cam_id, {}).get("capture_fps", 0.0))
            _draw_detections_and_hud(
                display,
                cam_id,
                zones,
                last_detections,
                dwell_sm,
                capture_fps=cap_fps,
                inference_fps=inference_fps,
                device=detector.active_device,
            )
            mjpeg_server.update_frame(cam_id, display)

            if settings.show_local_window:
                cv2.imshow(window_name, display)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    logger.info("Exit key pressed; shutting down.")
                    break
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received; shutting down.")
    finally:
        mjpeg_server.stop()
        cam_manager.stop_all()
        evidence.shutdown()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    sys.exit(main())