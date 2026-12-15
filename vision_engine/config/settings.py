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
    zones_config_path: Path = Path("vision_engine/config/zones.json")
    evidence_dir: Path = Path("captures")
    pre_event_seconds: float = 10.0
    post_event_seconds: float = 15.0
    evidence_fps: float = 15.0
    max_storage_mb: int = 2048
    retention_days: int = 7
    track_loss_grace_sec: float = 2.0
    mjpeg_host: str = "127.0.0.1"
    mjpeg_port: int = 8081
    stream_token: str = ""
    show_local_window: bool = True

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
        if self.pre_event_seconds < 0 or self.post_event_seconds < 0:
            raise ValueError("pre_event_seconds and post_event_seconds must be >= 0.")
        if self.track_loss_grace_sec < 0:
            raise ValueError("track_loss_grace_sec must be >= 0.")


def _load_yaml_defaults(yaml_path: Path) -> dict[str, Any]:
    if not yaml_path.exists():
        return {}
    with yaml_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return dict(data.get("vision", {}))


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings(
    env_path: Path | None = None,
    yaml_path: Path | None = None,
) -> VisionSettings:
    """Load settings with precedence: environment variables > .env > default.yaml."""
    load_dotenv(dotenv_path=env_path, override=False)

    default_yaml = yaml_path or Path(__file__).resolve().parent / "default.yaml"
    defaults = _load_yaml_defaults(default_yaml)

    return VisionSettings(
        model_path=Path(os.getenv("YOLO_MODEL_PATH", defaults.get("model_path", "models/yolov8n.pt"))),
        imgsz=int(os.getenv("YOLO_IMGSZ", defaults.get("imgsz", 640))),
        confidence=float(os.getenv("YOLO_CONF", defaults.get("confidence", 0.45))),
        inference_fps=float(os.getenv("INFERENCE_FPS", defaults.get("inference_fps", 15))),
        device=os.getenv("DEVICE", str(defaults.get("device", "auto"))).strip().lower(),
        camera_index=int(os.getenv("CAMERA_INDEX", defaults.get("camera_index", 0))),
        log_level=os.getenv("LOG_LEVEL", str(defaults.get("log_level", "INFO"))).strip().upper(),
        zones_config_path=Path(
            os.getenv("ZONES_CONFIG_PATH", defaults.get("zones_config_path", "vision_engine/config/zones.json"))
        ),
        evidence_dir=Path(os.getenv("EVIDENCE_DIR", defaults.get("evidence_dir", "captures"))),
        pre_event_seconds=float(os.getenv("PRE_EVENT_SECONDS", defaults.get("pre_event_seconds", 10.0))),
        post_event_seconds=float(os.getenv("POST_EVENT_SECONDS", defaults.get("post_event_seconds", 15.0))),
        evidence_fps=float(os.getenv("EVIDENCE_FPS", defaults.get("evidence_fps", 15.0))),
        max_storage_mb=int(os.getenv("MAX_STORAGE_MB", defaults.get("max_storage_mb", 2048))),
        retention_days=int(os.getenv("RETENTION_DAYS", defaults.get("retention_days", 7))),
        track_loss_grace_sec=float(
            os.getenv("TRACK_LOSS_GRACE_SEC", defaults.get("track_loss_grace_sec", 2.0))
        ),
        mjpeg_host=os.getenv("MJPEG_HOST", str(defaults.get("mjpeg_host", "127.0.0.1"))).strip(),
        mjpeg_port=int(os.getenv("MJPEG_PORT", defaults.get("mjpeg_port", 8081))),
        stream_token=os.getenv("STREAM_TOKEN", str(defaults.get("stream_token", ""))).strip(),
        show_local_window=_parse_bool(
            os.getenv("SHOW_LOCAL_WINDOW", str(defaults.get("show_local_window", "true")))
        ),
    )