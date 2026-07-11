from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


def host_root() -> Path:
    env_root = os.environ.get("AGENT_FARM_HOST_ROOT") or os.environ.get("AGENT_FARM_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parents[3]


def project_root(host: Path) -> Path:
    env_root = os.environ.get("AGENT_FARM_PROJECT_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return host.parent


ROOT = host_root()


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def config_path(root: Path) -> Path:
    private_config = root / "config.yaml"
    if private_config.exists():
        return private_config
    return root / "config.example.yaml"


@dataclass(frozen=True)
class TopicConfig:
    telemetry: str
    status: str
    command: str
    ack: str


@dataclass(frozen=True)
class MqttSettings:
    host: str
    port: int
    keepalive_seconds: int
    device_id: str
    client_id: str
    qos: int
    topics: TopicConfig
    retained_message_seconds: float
    ack_seconds: float


@dataclass(frozen=True)
class SafetySettings:
    dry_run: bool
    require_device_online: bool
    max_telemetry_age_seconds: int
    min_water_level: float
    max_pump_duration_ms: int
    default_pump_duration_ms: int
    min_interval_minutes: int
    max_daily_waterings: int


@dataclass(frozen=True)
class RuntimeSettings:
    root: Path
    project_root: Path
    data_dir: Path
    mqtt: MqttSettings
    plant: dict[str, Any]
    safety: SafetySettings
    claude_bin: str
    claude_args: list[str]
    claude_timeout_seconds: int


def _topic_config(raw: dict[str, Any], device_id: str) -> TopicConfig:
    topics = raw.get("topics") or {}
    base = f"plant/{device_id}"
    return TopicConfig(
        telemetry=str(topics.get("telemetry", f"{base}/telemetry")),
        status=str(topics.get("status", f"{base}/status")),
        command=str(topics.get("command", f"{base}/cmd")),
        ack=str(topics.get("ack", f"{base}/ack")),
    )


def _mqtt_settings(raw: dict[str, Any]) -> MqttSettings:
    timeouts = raw.get("timeouts", {})
    device_id = str(raw.get("device_id", "esp32-01"))
    return MqttSettings(
        host=str(raw.get("host", "localhost")),
        port=int(raw.get("port", 1883)),
        keepalive_seconds=int(raw.get("keepalive_seconds", 30)),
        device_id=device_id,
        client_id=str(raw.get("client_id", "agentfarm-host")),
        qos=int(raw.get("qos", 1)),
        topics=_topic_config(raw, device_id),
        retained_message_seconds=float(timeouts.get("retained_message_seconds", 4)),
        ack_seconds=float(timeouts.get("ack_seconds", 8)),
    )


def _safety_settings(raw: dict[str, Any]) -> SafetySettings:
    return SafetySettings(
        dry_run=bool(raw.get("dry_run", True)),
        require_device_online=bool(raw.get("require_device_online", True)),
        max_telemetry_age_seconds=int(raw.get("max_telemetry_age_seconds", 180)),
        min_water_level=float(raw.get("min_water_level", 2.0)),
        max_pump_duration_ms=int(raw.get("max_pump_duration_ms", 5000)),
        default_pump_duration_ms=int(raw.get("default_pump_duration_ms", 1000)),
        min_interval_minutes=int(raw.get("min_interval_minutes", 30)),
        max_daily_waterings=int(raw.get("max_daily_waterings", 4)),
    )


def load_settings(root: Path | None = None, project: Path | None = None) -> RuntimeSettings:
    actual_root = root or ROOT
    actual_project_root = project or project_root(actual_root)
    config = load_yaml(config_path(actual_root))

    mqtt_raw = config.get("mqtt") or {}
    plant = config.get("plant") or {}
    safety_raw = config.get("safety") or {}
    claude_raw = config.get("claude") or {}

    claude_args = str(claude_raw.get("args", "--print")).split()
    timeout = int(claude_raw.get("timeout_seconds", 120))

    return RuntimeSettings(
        root=actual_root,
        project_root=actual_project_root,
        data_dir=actual_root / "data",
        mqtt=_mqtt_settings(mqtt_raw),
        plant=plant,
        safety=_safety_settings(safety_raw),
        claude_bin=str(claude_raw.get("bin", "claude")),
        claude_args=claude_args,
        claude_timeout_seconds=timeout,
    )
