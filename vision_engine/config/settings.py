from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

VALID_DEVICES = {"auto", "cuda", "cpu"}


@dataclass(frozen=True)
class VisionSettings:
    """Immutable runtime settings for the vision engine."""

    model_path: Path
    imgsz: int
    confidence: float
    inference_fps: float
    device: str
    camera_index: int
    log_level: str

    def __post_init__(self) -> None:
        if self.device not in VALID_DEVICES:
            raise ValueError(f"Invalid device '{self.device}'. Must be one of {sorted(VALID_DEVICES)}.")
        if self.imgsz <= 0 or self.imgsz % 32 != 0:
            raise ValueError(f"imgsz must be a positive multiple of 32, got {self.imgsz}.")
        if not (0.0 < self.confidence <= 1.0):
            raise ValueError(f"confidence must be in (0.0, 1.0], got {self.confidence}.")
        if self.inference_fps <= 0:
            raise ValueError(f"inference_fps must be > 0, got {self.inference_fps}.")
        if self.camera_index < 0:
            raise ValueError(f"camera_index must be >= 0, got {self.camera_index}.")


def _load_yaml_defaults(yaml_path: Path) -> dict[str, Any]:
    if not yaml_path.exists():
        return {}
    with yaml_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return dict(data.get("vision", {}))


def load_settings(
    env_path: Path | None = None,
    yaml_path: Path | None = None,
) -> VisionSettings:
    """Load settings with precedence: environment variables > .env > default.yaml.

    Args:
        env_path: Optional explicit path to a .env file.
        yaml_path: Optional explicit path to a YAML defaults file.

    Returns:
        Validated VisionSettings instance.
    """
    load_dotenv(dotenv_path=env_path, override=False)

    default_yaml = yaml_path or Path(__file__).resolve().parent / "default.yaml"
    defaults = _load_yaml_defaults(default_yaml)

    model_path = Path(os.getenv("YOLO_MODEL_PATH", defaults.get("model_path", "models/yolov8n.pt")))
    imgsz = int(os.getenv("YOLO_IMGSZ", defaults.get("imgsz", 640)))
    confidence = float(os.getenv("YOLO_CONF", defaults.get("confidence", 0.45)))
    inference_fps = float(os.getenv("INFERENCE_FPS", defaults.get("inference_fps", 15)))
    device = os.getenv("DEVICE", str(defaults.get("device", "auto"))).strip().lower()
    camera_index = int(os.getenv("CAMERA_INDEX", defaults.get("camera_index", 0)))
    log_level = os.getenv("LOG_LEVEL", str(defaults.get("log_level", "INFO"))).strip().upper()

    return VisionSettings(
        model_path=model_path,
        imgsz=imgsz,
        confidence=confidence,
        inference_fps=inference_fps,
        device=device,
        camera_index=camera_index,
        log_level=log_level,
    )