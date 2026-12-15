from __future__ import annotations

import time
import numpy as np
import torch

from vision_engine.config.settings import load_settings
from vision_engine.detectors.yolo_detector import YOLOPersonDetector


def main() -> None:
    settings = load_settings()
    detector = YOLOPersonDetector(
        model_path=settings.model_path,
        imgsz=settings.imgsz,
        confidence=settings.confidence,
        device=settings.device,
    )
    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)

    for _ in range(10):
        detector.track(frame)

    if detector.active_device == "cuda":
        torch.cuda.reset_peak_memory_stats()

    n_frames = 100
    t0 = time.perf_counter()
    for _ in range(n_frames):
        detector.track(frame)
    elapsed = time.perf_counter() - t0

    avg_ms = (elapsed / n_frames) * 1000.0
    fps = n_frames / elapsed
    print("=== Vision Engine Benchmark ===")
    print(f"Active Device : {detector.active_device}")
    print(f"Image Size    : {detector.active_imgsz}")
    print(f"Frames        : {n_frames}")
    print(f"Mean Latency  : {avg_ms:.2f} ms/frame")
    print(f"Throughput    : {fps:.2f} FPS")
    if detector.active_device == "cuda":
        peak_mb = torch.cuda.max_memory_allocated() / (1024**2)
        print(f"Peak VRAM     : {peak_mb:.1f} MB")


if __name__ == "__main__":
    main()