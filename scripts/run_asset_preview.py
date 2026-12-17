from __future__ import annotations

import platform
import sys
import time

import cv2
import torch
from ultralytics import YOLO

from vision_engine.behavior.assets import (
    AssetConfig,
    AssetDetection,
    AssetStatus,
    ProtectedAssetMonitor,
)

# COCO classes: person, bicycle, car, motorcycle, backpack, handbag, suitcase, bottle, cup, laptop, cell phone
TRACK_CLASSES = [0, 1, 2, 3, 24, 26, 28, 39, 41, 63, 67]
MODEL_PATH = "models/yolov8m.pt"
IMGSZ = 960
CONF = 0.30
MOVEMENT_COOLDOWN_SEC = 3.0


def main() -> None:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Loading high-accuracy model '{MODEL_PATH}' on {device.upper()} (imgsz={IMGSZ})...")
    model = YOLO(MODEL_PATH)
    monitor = ProtectedAssetMonitor(
        AssetConfig(
            missing_grace_sec=5.0,
            occlusion_grace_sec=2.5,
            movement_iou_threshold=0.55,
        )
    )

    # Optional: pass a video file path -> python -m scripts.run_asset_preview path\to\video.mp4
    if len(sys.argv) > 1:
        source = sys.argv[1]
        cap = cv2.VideoCapture(source)
        print(f"Using video file: {source}")
    else:
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        cap = cv2.VideoCapture(0, backend)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)
        print("Using live webcam (index 0)")

    last_alert_ts: dict[str, float] = {}
    prev_t = time.perf_counter()
    fps = 0.0
    print("Controls: A = Lock largest object | C = Clear | Q = Quit")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            now = time.monotonic()
            t = time.perf_counter()
            inst = 1.0 / max(t - prev_t, 1e-6)
            fps = 0.9 * fps + 0.1 * inst if fps else inst
            prev_t = t

            results = model.predict(
                frame,
                classes=TRACK_CLASSES,
                imgsz=IMGSZ,
                conf=CONF,
                iou=0.45,
                device=device,
                verbose=False,
            )
            dets: list[AssetDetection] = []
            if results and results[0].boxes is not None:
                for b in results[0].boxes:
                    x1, y1, x2, y2 = (int(v) for v in b.xyxy[0].tolist())
                    cls_id = int(b.cls[0].item())
                    cls_name = model.names[cls_id]
                    dets.append(AssetDetection((x1, y1, x2, y2), float(b.conf[0].item()), cls_name))

            for state, sig in monitor.update(dets, now):
                key = f"{state.asset_id}:{sig}"
                if (now - last_alert_ts.get(key, -999.0)) >= MOVEMENT_COOLDOWN_SEC:
                    last_alert_ts[key] = now
                    print(f"[ASSET ALERT] {state.asset_name} -> {state.status.value} ({sig})")

            for d in dets:
                x1, y1, x2, y2 = d.bbox_xyxy
                color = (180, 180, 180) if d.class_name == "person" else (0, 220, 255)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(
                    frame,
                    f"{d.class_name} {d.confidence:.2f}",
                    (x1, max(18, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.52,
                    color,
                    2,
                )

            for a in monitor.assets:
                x1, y1, x2, y2 = a.anchor_bbox
                acolor = (0, 220, 120)
                if a.status == AssetStatus.TEMPORARILY_OCCLUDED:
                    acolor = (0, 200, 255)
                elif a.status in (AssetStatus.MOVEMENT_DETECTED, AssetStatus.MISSING_CANDIDATE):
                    acolor = (0, 60, 255)
                cv2.rectangle(frame, (x1, y1), (x2, y2), acolor, 3)
                cv2.putText(
                    frame,
                    f"PROTECTED {a.object_class}: {a.status.value}",
                    (x1, max(22, y1 - 12)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    acolor,
                    2,
                )

            cv2.putText(
                frame,
                f"V2.2 YOLOv8m | {device.upper()} | imgsz:{IMGSZ} | FPS:{fps:.1f} | A:Lock C:Clear Q:Quit",
                (10, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (255, 255, 255),
                2,
            )
            cv2.imshow("V2.2 High-Accuracy Protected Asset Preview", frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            if key in (ord("c"), ord("C")):
                monitor.clear()
                print("Cleared protected assets.")
            if key in (ord("a"), ord("A")):
                non_person = [d for d in dets if d.class_name != "person"]
                if non_person:
                    target = max(non_person, key=lambda d: (d.bbox_xyxy[2] - d.bbox_xyxy[0]) * (d.bbox_xyxy[3] - d.bbox_xyxy[1]))
                    monitor.register_asset("asset_1", target.class_name.title(), target.class_name, target.bbox_xyxy, now=now)
                    print(f"Locked '{target.class_name}' as Protected Asset!")
                else:
                    print("No object detected to lock.")
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()