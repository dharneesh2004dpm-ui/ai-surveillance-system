from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

import cv2
import torch
import ultralytics
from dotenv import load_dotenv


def check_webcam(camera_index: int) -> tuple[bool, str]:
    """Attempt to open the configured webcam and read one frame."""
    backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
    cap = cv2.VideoCapture(camera_index, backend)
    if not cap.isOpened() and backend != cv2.CAP_ANY:
        cap = cv2.VideoCapture(camera_index, cv2.CAP_ANY)

    if not cap.isOpened():
        return False, f"Failed to open camera index {camera_index}"

    try:
        ok, frame = cap.read()
        if not ok or frame is None:
            return False, f"Camera {camera_index} opened, but failed to read a frame"
        h, w = frame.shape[:2]
        return True, f"Opened camera {camera_index} ({w}x{h})"
    finally:
        cap.release()


def main() -> int:
    load_dotenv(dotenv_path=Path(".env"), override=False)
    camera_index = int(os.getenv("CAMERA_INDEX", "0"))

    print("=== Environment Verification ===")
    print(f"Python Version : {platform.python_version()} ({platform.architecture()[0]})")
    print(f"OS             : {platform.system()} {platform.release()}")
    print(f"PyTorch        : {torch.__version__}")
    print(f"Ultralytics    : {ultralytics.__version__}")
    print(f"OpenCV         : {cv2.__version__}")

    cuda_ok = torch.cuda.is_available()
    print(f"CUDA Available : {cuda_ok}")

    if cuda_ok:
        gpu_name = torch.cuda.get_device_name(0)
        free_bytes, total_bytes = torch.cuda.mem_get_info(0)
        free_gb = free_bytes / (1024**3)
        total_gb = total_bytes / (1024**3)
        print(f"GPU Name       : {gpu_name}")
        print(f"VRAM           : {free_gb:.2f} GB free / {total_gb:.2f} GB total")
    else:
        print("GPU Name       : None (CPU mode will be used)")

    cam_ok, cam_msg = check_webcam(camera_index)
    print(f"Webcam Check   : {'PASS' if cam_ok else 'FAIL'} - {cam_msg}")
    print("================================")

    return 0 if cam_ok else 1


if __name__ == "__main__":
    sys.exit(main())