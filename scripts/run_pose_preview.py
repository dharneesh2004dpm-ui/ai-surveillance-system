from __future__ import annotations

import platform
import time

import cv2

from vision_engine.behavior.posture import (
    PostureConfig,
    PostureTemporalValidator,
    detect_raw_posture_signals,
)
from vision_engine.detectors.pose_detector import YOLOPoseDetector


def main() -> None:
    detector = YOLOPoseDetector()
    validator = PostureTemporalValidator(PostureConfig(confirm_frames=4))

    backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
    cap = cv2.VideoCapture(0, backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)

    prev = time.perf_counter()
    fps = 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            now = time.perf_counter()
            fps = 0.9 * fps + 0.1 * (1.0 / max(now - prev, 1e-6)) if fps else 1.0 / max(now - prev, 1e-6)
            prev = now

            persons = detector.track(frame)
            for p in persons:
                x1, y1, x2, y2 = p.bbox_xyxy
                tid = p.track_id if p.track_id is not None else -1
                raw = detect_raw_posture_signals(p.keypoints, validator.config)
                confirmed = validator.update(tid, raw) if tid >= 0 else sorted(raw)

                color = (0, 80, 255) if confirmed else (0, 220, 120)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                for x, y, c in p.keypoints:
                    if c >= 0.35:
                        cv2.circle(frame, (int(x), int(y)), 3, (255, 220, 0), -1)

                label = f"ID:{tid} " + (", ".join(confirmed) if confirmed else "normal")
                cv2.putText(frame, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2)

            cv2.putText(frame, f"V2.1 Pose | {detector.active_device.upper()} | FPS:{fps:.1f}", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.imshow("V2.1 Pose Preview (Press Q to quit)", frame)
            if (cv2.waitKey(1) & 0xFF) in (ord("q"), ord("Q"), 27):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()