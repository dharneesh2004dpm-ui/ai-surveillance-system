from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import torch

from vision_engine.config.settings import VisionSettings, load_settings
from vision_engine.detectors.base import Detection
from vision_engine.detectors.yolo_detector import YOLOPersonDetector


def test_detection_foot_point() -> None:
    det = Detection(bbox_xyxy=(100, 50, 200, 250), confidence=0.9, class_id=0, class_name="person")
    assert det.foot_point == (150, 250)


def test_settings_validation_rejects_invalid_values() -> None:
    with pytest.raises(ValueError, match="Invalid device"):
        VisionSettings(Path("models/yolov8n.pt"), 640, 0.5, 15, "tpu", 0, "INFO")

    with pytest.raises(ValueError, match="multiple of 32"):
        VisionSettings(Path("models/yolov8n.pt"), 500, 0.5, 15, "cpu", 0, "INFO")

    with pytest.raises(ValueError, match="confidence"):
        VisionSettings(Path("models/yolov8n.pt"), 640, 1.5, 15, "cpu", 0, "INFO")


def test_load_settings_reads_env_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DEVICE", "cpu")
    monkeypatch.setenv("YOLO_IMGSZ", "320")
    monkeypatch.setenv("YOLO_CONF", "0.60")
    monkeypatch.setenv("INFERENCE_FPS", "10")
    monkeypatch.setenv("CAMERA_INDEX", "1")

    settings = load_settings(env_path=tmp_path / "missing.env")
    assert settings.device == "cpu"
    assert settings.imgsz == 320
    assert settings.confidence == pytest.approx(0.60)
    assert settings.inference_fps == pytest.approx(10.0)
    assert settings.camera_index == 1


@patch("vision_engine.detectors.yolo_detector.YOLO")
def test_yolo_detector_oom_steps_down_imgsz_then_falls_back_to_cpu(mock_yolo_cls: MagicMock) -> None:
    mock_model = MagicMock()
    mock_yolo_cls.return_value = mock_model

    oom_err = torch.cuda.OutOfMemoryError("CUDA out of memory")
    empty_result = MagicMock()
    empty_result.boxes = []
    mock_model.predict.side_effect = [oom_err, oom_err, oom_err, [empty_result]]

    with patch("torch.cuda.is_available", return_value=True), patch("torch.cuda.empty_cache"):
        detector = YOLOPersonDetector(model_path=Path("models/yolov8n.pt"), imgsz=640, device="auto")
        assert detector.active_device == "cuda"

        dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        detections = detector.detect(dummy_frame)

        assert detections == []
        assert detector.active_imgsz == 320
        assert detector.active_device == "cpu"
        assert mock_model.predict.call_count == 4
