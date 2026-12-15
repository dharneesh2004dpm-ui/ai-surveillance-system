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
    telegram_enabled: bool = True
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    alert_cooldown_sec: float = 30.0
    alert_risk_threshold: int = 40
    siren_enabled: bool = True
    siren_sound_path: Path = Path("assets/siren.wav")
    dashboard_url: str = "http://127.0.0.1:5173"
    outbox_db_path: Path = Path("logs/outbox_events.sqlite3")
    django_api_url: str = "http://127.0.0.1:8000"
    engine_service_token: str = "dev-engine-service-token-change-me"
    django_sync_enabled: bool = True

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
        if self.alert_cooldown_sec < 0:
            raise ValueError("alert_cooldown_sec must be >= 0.")
        if not (0 <= self.alert_risk_threshold <= 100):
            raise ValueError("alert_risk_threshold must be between 0 and 100.")


def _load_yaml_defaults(yaml_path: Path) -> dict[str, Any]:
    if not yaml_path.exists():
        return {}
    with yaml_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return dict(data.get("vision", {}))


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings(env_path: Path | None = None, yaml_path: Path | None = None) -> VisionSettings:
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
        zones_config_path=Path(os.getenv("ZONES_CONFIG_PATH", defaults.get("zones_config_path", "vision_engine/config/zones.json"))),
        evidence_dir=Path(os.getenv("EVIDENCE_DIR", defaults.get("evidence_dir", "captures"))),
        pre_event_seconds=float(os.getenv("PRE_EVENT_SECONDS", defaults.get("pre_event_seconds", 10.0))),
        post_event_seconds=float(os.getenv("POST_EVENT_SECONDS", defaults.get("post_event_seconds", 15.0))),
        evidence_fps=float(os.getenv("EVIDENCE_FPS", defaults.get("evidence_fps", 15.0))),
        max_storage_mb=int(os.getenv("MAX_STORAGE_MB", defaults.get("max_storage_mb", 2048))),
        retention_days=int(os.getenv("RETENTION_DAYS", defaults.get("retention_days", 7))),
        track_loss_grace_sec=float(os.getenv("TRACK_LOSS_GRACE_SEC", defaults.get("track_loss_grace_sec", 2.0))),
        mjpeg_host=os.getenv("MJPEG_HOST", str(defaults.get("mjpeg_host", "127.0.0.1"))).strip(),
        mjpeg_port=int(os.getenv("MJPEG_PORT", defaults.get("mjpeg_port", 8081))),
        stream_token=os.getenv("STREAM_TOKEN", str(defaults.get("stream_token", ""))).strip(),
        show_local_window=_parse_bool(os.getenv("SHOW_LOCAL_WINDOW", str(defaults.get("show_local_window", "true")))),
        telegram_enabled=_parse_bool(os.getenv("TELEGRAM_ENABLED", str(defaults.get("telegram_enabled", "true")))),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        alert_cooldown_sec=float(os.getenv("ALERT_COOLDOWN_SEC", defaults.get("alert_cooldown_sec", 30.0))),
        alert_risk_threshold=int(os.getenv("ALERT_RISK_THRESHOLD", defaults.get("alert_risk_threshold", 40))),
        siren_enabled=_parse_bool(os.getenv("SIREN_ENABLED", str(defaults.get("siren_enabled", "true")))),
        siren_sound_path=Path(os.getenv("SIREN_SOUND_PATH", defaults.get("siren_sound_path", "assets/siren.wav"))),
        dashboard_url=os.getenv("DASHBOARD_URL", str(defaults.get("dashboard_url", "http://127.0.0.1:5173"))).strip(),
        outbox_db_path=Path(os.getenv("OUTBOX_DB_PATH", defaults.get("outbox_db_path", "logs/outbox_events.sqlite3"))),
        django_api_url=os.getenv("DJANGO_API_URL", "http://127.0.0.1:8000").strip(),
        engine_service_token=os.getenv("ENGINE_SERVICE_TOKEN", "dev-engine-service-token-change-me").strip(),
        django_sync_enabled=_parse_bool(os.getenv("DJANGO_SYNC_ENABLED", "true")),
    )