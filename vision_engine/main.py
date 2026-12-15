from __future__ import annotations

import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2

from vision_engine.alerts.cooldown import CooldownManager
from vision_engine.alerts.outbox_queue import LocalEventQueue
from vision_engine.alerts.siren import SirenPlayer
from vision_engine.alerts.telegram_worker import TelegramAlertPayload, TelegramAlertWorker
from vision_engine.api_client.django_client import DjangoSyncWorker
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
    siren_muted: bool,
    armed: bool,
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
        cv2.putText(frame, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2, cv2.LINE_AA)

    arm_tag = "ARMED" if armed else "DISARMED"
    mute_tag = "MUTED" if siren_muted else "ON"
    hud = (
        f"Cam:{camera_id} | {device.upper()} | Cap:{capture_fps:.1f} | "
        f"Inf:{inference_fps:.1f} | {arm_tag} | Siren:{mute_tag}"
    )
    cv2.rectangle(frame, (8, 8), (min(frame.shape[1] - 8, 840), 38), (15, 15, 20), -1)
    cv2.putText(frame, hud, (16, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (240, 240, 240), 1, cv2.LINE_AA)


def main() -> int:
    settings = load_settings()
    logger = setup_logging(level=settings.log_level, log_file=Path("logs/vision_engine.log"))
    logger.info("Starting AI Surveillance Vision Engine (V1 Complete)...")

    cam_id = str(settings.camera_index)
    cam_name = "Primary Webcam"
    zones_by_cam = load_zones_config(settings.zones_config_path)
    local_zones = zones_by_cam.get(cam_id, [])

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

    cooldown = CooldownManager(cooldown_seconds=settings.alert_cooldown_sec)
    siren = SirenPlayer(
        sound_path=settings.siren_sound_path,
        enabled=settings.siren_enabled,
        risk_threshold=settings.alert_risk_threshold,
    )
    telegram_worker = TelegramAlertWorker(
        bot_token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
        cooldown_manager=cooldown,
        enabled=settings.telegram_enabled,
    )
    telegram_worker.start()

    outbox = LocalEventQueue(db_path=settings.outbox_db_path)
    django_sync = DjangoSyncWorker(
        api_base_url=settings.django_api_url,
        service_token=settings.engine_service_token,
        outbox=outbox,
        enabled=settings.django_sync_enabled,
    )
    django_sync.start()

    cam_manager = CameraManager()
    cam_manager.add_camera(
        CameraConfig(
            camera_id=cam_id,
            name=cam_name,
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
            "pending_outbox": outbox.count_pending(),
            "armed": django_sync.is_armed,
        },
    )
    mjpeg_server.start()

    min_inf_interval = 1.0 / settings.inference_fps
    last_inf_time = 0.0
    last_frame_ts = 0.0
    last_detections: list[Detection] = []
    window_name = "AI Surveillance V1 (Q:Quit | M:Mute | S:Stop Siren)"

    try:
        while True:
            frame, frame_ts = cam_manager.get_frame(cam_id)
            if frame is None or frame_ts == last_frame_ts:
                time.sleep(0.01)
                continue
            last_frame_ts = frame_ts

            now = time.monotonic()
            evidence.push_frame(cam_id, frame, now_monotonic=now)
            django_sync.update_health_snapshot({"cameras": cam_manager.get_health()})

            _rz = django_sync.get_remote_zones()
            active_zones = _rz if _rz is not None else local_zones
            armed = django_sync.is_armed

            if (now - last_inf_time) >= min_inf_interval:
                inf_start = time.perf_counter()
                last_detections = detector.track(frame)
                inf_elapsed = max(time.perf_counter() - inf_start, 1e-6)
                inst_inf = 1.0 / inf_elapsed
                inference_fps = 0.9 * inference_fps + 0.1 * inst_inf if inference_fps > 0 else inst_inf
                last_inf_time = now

                if armed:
                    h, w = frame.shape[:2]
                    new_events = dwell_sm.update(cam_id, active_zones, last_detections, w, h, now=now)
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
                            active_zones,
                            last_detections,
                            dwell_sm,
                            capture_fps=cam_manager.get_health()[cam_id]["capture_fps"],
                            inference_fps=inference_fps,
                            device=detector.active_device,
                            siren_muted=siren.is_muted,
                            armed=armed,
                        )
                        snap_path, clip_path = evidence.trigger_incident_evidence(
                            event_id=event_id,
                            camera_id=cam_id,
                            annotated_frame=annotated,
                            now_monotonic=now,
                        )

                        summary = f"Person track #{ev.track_id} lingered in '{ev.zone_name}' for {ev.dwell_seconds:.1f}s."
                        event_payload = {
                            "event_id": event_id,
                            "camera_id": cam_id,
                            "camera_name": cam_name,
                            "threat_type": "Restricted Zone Loitering Candidate",
                            "timestamp": ts_iso,
                            "confidence": round(ev.confidence, 3),
                            "risk_score": assessment.risk_score,
                            "risk_level": assessment.risk_level,
                            "description": summary,
                            "zone_id": ev.zone_id,
                            "zone_name": ev.zone_name,
                            "track_id": ev.track_id,
                            "image_path": str(snap_path) if snap_path else None,
                            "video_path": str(clip_path) if clip_path else None,
                            "contributing_signals": [s.to_dict() for s in assessment.contributing_signals],
                        }
                        outbox.enqueue(event_id, event_payload)

                        siren.trigger(assessment.risk_score)
                        telegram_worker.enqueue(
                            TelegramAlertPayload(
                                event_id=event_id,
                                camera_id=cam_id,
                                camera_name=cam_name,
                                threat_type="Restricted Zone Loitering Candidate",
                                timestamp_iso=ts_iso,
                                risk_score=assessment.risk_score,
                                risk_level=assessment.risk_level,
                                summary=summary,
                                snapshot_path=snap_path,
                                dashboard_url=settings.dashboard_url,
                            )
                        )

            display = frame.copy()
            cap_fps = float(cam_manager.get_health().get(cam_id, {}).get("capture_fps", 0.0))
            _draw_detections_and_hud(
                display,
                cam_id,
                active_zones,
                last_detections,
                dwell_sm,
                capture_fps=cap_fps,
                inference_fps=inference_fps,
                device=detector.active_device,
                siren_muted=siren.is_muted,
                armed=armed,
            )
            mjpeg_server.update_frame(cam_id, display)

            if settings.show_local_window:
                cv2.imshow(window_name, display)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    break
                if key in (ord("m"), ord("M")):
                    siren.toggle_mute()
                if key in (ord("s"), ord("S")):
                    siren.stop()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received; shutting down.")
    finally:
        django_sync.stop()
        telegram_worker.shutdown()
        siren.shutdown()
        mjpeg_server.stop()
        cam_manager.stop_all()
        evidence.shutdown()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    sys.exit(main())