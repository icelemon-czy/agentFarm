---
name: plant-status
description: "Read-only plant and ESP32 status diagnosis for AgentFarm. Use when the user asks about current plant status, device online/offline state, latest sensor readings, water level, soil moisture, pump or LED state, telemetry freshness, or whether the hardware is communicating."
---

# Plant Status Skill

Use this skill to answer “现在植物/设备怎么样？” for AgentFarm.

This skill is read-only. Do not publish MQTT commands, do not write files, and do not trigger hardware.

## What To Read

Prefer project-local evidence in this order:

1. `host/data/telemetry.jsonl`: latest recorded ESP32 telemetry.
2. `host/data/runs.jsonl`: latest Agent context/result and recorded `skill_path`.
3. MQTT retained/live read of `plant/<device_id>/status` and `plant/<device_id>/telemetry`, if the user wants current hardware communication checked.
4. `host/config.yaml` or `host/config.example.yaml` for `mqtt.device_id` and broker settings.

Use `host/config.yaml` when present; otherwise use `host/config.example.yaml`.

## Read-Only MQTT Check

Only subscribe/read these topics:

```text
plant/<device_id>/status
plant/<device_id>/telemetry
```

Never publish to:

```text
plant/<device_id>/cmd
```

## Report

Summarize:

- device status: online/offline/unknown
- telemetry freshness and latest `seq`
- `temp_c`, `air_humidity`, `soil_percent`, `water_level`, `light_raw`
- `pump_state` and `led_state`
- whether readings look safe, stale, missing, or contradictory

Be explicit about source: live MQTT, retained MQTT, or local JSONL logs.
