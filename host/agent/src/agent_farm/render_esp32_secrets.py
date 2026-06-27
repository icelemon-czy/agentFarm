from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml


def host_root() -> Path:
    return Path(__file__).resolve().parents[3]


def project_root() -> Path:
    return host_root().parent


def default_esp32_config() -> Path:
    config = project_root() / "esp32" / "config.yaml"
    if config.exists():
        return config
    return project_root() / "esp32" / "config.example.yaml"


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def require_string(raw: dict[str, Any], dotted: str) -> str:
    value: Any = raw
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            raise ValueError(f"Missing required config value: {dotted}")
        value = value[part]
    text = str(value).strip()
    if not text:
        raise ValueError(f"Empty required config value: {dotted}")
    return text


def require_int(raw: dict[str, Any], dotted: str) -> int:
    return int(require_string(raw, dotted))


def c_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def render_secrets_h(config: dict[str, Any]) -> str:
    ssid = require_string(config, "wifi.ssid")
    password = require_string(config, "wifi.password")
    mqtt_host = require_string(config, "mqtt.host")
    mqtt_port = require_int(config, "mqtt.port")
    device_id = require_string(config, "device.id")
    return "\n".join(
        [
            "#pragma once",
            "",
            "// Generated from esp32/config.yaml. Do not commit this file.",
            f'#define WIFI_SSID "{c_string(ssid)}"',
            f'#define WIFI_PASSWORD "{c_string(password)}"',
            "",
            "// Use the host machine LAN IP address here, not localhost.",
            f'#define MQTT_HOST "{c_string(mqtt_host)}"',
            f"#define MQTT_PORT {mqtt_port}",
            "",
            f'#define DEVICE_ID "{c_string(device_id)}"',
            "",
        ]
    )


def render(config_path: Path) -> Path:
    config = load_yaml(config_path)
    target = project_root() / "esp32" / "plant_watering_device" / "secrets.h"
    target.write_text(render_secrets_h(config), encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render ESP32 secrets.h from esp32/config.yaml.")
    parser.add_argument(
        "--config",
        default=str(default_esp32_config()),
        help="Path to esp32 config.yaml",
    )
    args = parser.parse_args(argv)
    config_path = Path(args.config).expanduser().resolve()
    if not config_path.exists():
        print(f"Missing ESP32 config file: {config_path}", file=sys.stderr)
        print("From the project root, create it with: cp esp32/config.example.yaml esp32/config.yaml", file=sys.stderr)
        return 2
    if config_path.name == "config.example.yaml":
        print(
            "Warning: using esp32/config.example.yaml placeholders. "
            "Create esp32/config.yaml for the real board before uploading.",
            file=sys.stderr,
        )
    try:
        target = render(config_path)
    except Exception as error:
        print(f"ESP32 secrets render failed: {error}", file=sys.stderr)
        return 1
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
