from __future__ import annotations

import platform

import cv2

from vision_engine.behavior.tampering import CameraTamperingDetector, TamperingConfig


def main() -> None:
    det = CameraTamperingDetector(TamperingConfig(confirm_frames=6, frozen_confirm_frames=20))
    backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
    cap = cv2.VideoCapture(0, backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)

    print("Controls: R = Reset Baseline | Q = Quit")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            sigs = det.update(frame)
            color = (0, 60, 255) if sigs else (0, 220, 120)
            status = ", ".join(sigs) if sigs else "CAMERA OK"

            cv2.rectangle(frame, (8, 8), (min(frame.shape[1] - 8, 620), 46), (15, 15, 20), -1)
            cv2.putText(frame, f"V2.3 Integrity: {status}", (16, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.62, color, 2)
            cv2.imshow("V2.3 Camera Tampering Preview (R:Reset | Q:Quit)", frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            if key in (ord("r"), ord("R")):
                det.reset_baseline()
                print("Baseline reset.")
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()