from __future__ import annotations

import platform
import sys
import time
from pathlib import Path

import cv2

from vision_engine.config.settings import load_settings
from vision_engine.detectors.base import Detection
from vision_engine.detectors.yolo_detector import YOLOPersonDetector
from vision_engine.utils.logging_config import setup_logging


def _open_camera(index: int) -> cv2.VideoCapture:
    backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    if not cap.isOpened() and backend != cv2.CAP_ANY:
        cap = cv2.VideoCapture(index, cv2.CAP_ANY)
    return cap


def _draw_overlay(
    frame,
    detections: list[Detection],
    capture_fps: float,
    inference_fps: float,
    device: str,
    imgsz: int,
) -> None:
    for det in detections:
        x1, y1, x2, y2 = det.bbox_xyxy
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 220, 120), 2)
        label = f"{det.class_name} {det.confidence:.2f}"
        cv2.putText(
            frame,
            label,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 220, 120),
            2,
            cv2.LINE_AA,
        )

    hud = (
        f"Device: {device.upper()} | imgsz: {imgsz} | "
        f"Cap FPS: {capture_fps:.1f} | Inf FPS: {inference_fps:.1f} | "
        f"Persons: {len(detections)}"
    )
    cv2.rectangle(frame, (8, 8), (min(frame.shape[1] - 8, 760), 38), (15, 15, 20), -1)
    cv2.putText(
        frame,
        hud,
        (16, 29),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (240, 240, 240),
        1,
        cv2.LINE_AA,
    )


def main() -> int:
    settings = load_settings()
    logger = setup_logging(level=settings.log_level, log_file=Path("logs/vision_engine.log"))
    logger.info("Starting Phase 1 Vision Engine preview...")

    detector = YOLOPersonDetector(
        model_path=settings.model_path,
        imgsz=settings.imgsz,
        confidence=settings.confidence,
        device=settings.device,
    )

    cap = _open_camera(settings.camera_index)
    if not cap.isOpened():
        logger.error("Unable to open webcam index %d. Exiting.", settings.camera_index)
        return 1

    min_inf_interval = 1.0 / settings.inference_fps
    last_inf_time = 0.0
    last_detections: list[Detection] = []
    capture_fps = 0.0
    inference_fps = 0.0
    prev_frame_time = time.perf_counter()

    window_name = "AI Surveillance - Phase 1 Preview (Press Q or ESC to quit)"
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                logger.warning("Empty frame received from webcam; retrying...")
                time.sleep(0.05)
                continue

            now = time.perf_counter()
            dt = max(now - prev_frame_time, 1e-6)
            capture_fps = 0.9 * capture_fps + 0.1 * (1.0 / dt) if capture_fps > 0 else (1.0 / dt)
            prev_frame_time = now

            if (now - last_inf_time) >= min_inf_interval:
                inf_start = time.perf_counter()
                last_detections = detector.detect(frame)
                inf_elapsed = max(time.perf_counter() - inf_start, 1e-6)
                inst_inf_fps = 1.0 / inf_elapsed
                inference_fps = (
                    0.9 * inference_fps + 0.1 * inst_inf_fps if inference_fps > 0 else inst_inf_fps
                )
                last_inf_time = now

            display_frame = frame.copy()
            _draw_overlay(
                display_frame,
                last_detections,
                capture_fps=capture_fps,
                inference_fps=inference_fps,
                device=detector.active_device,
                imgsz=detector.active_imgsz,
            )

            cv2.imshow(window_name, display_frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                logger.info("Exit key pressed. Shutting down cleanly.")
                break
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received. Shutting down cleanly.")
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    sys.exit(main())
