---
name: plant-config-check
description: "Read-only AgentFarm configuration consistency check. Use when the user asks whether Host and ESP32 config match, why ESP32 cannot connect, whether MQTT_HOST or DEVICE_ID is correct, whether dry_run is enabled, or wants a preflight check before Arduino upload or Agent run."
---

# Plant Config Check Skill

Use this skill to inspect AgentFarm configuration consistency.

This skill is read-only. Do not edit `host/config.yaml`, do not edit ESP32 `config.h`, and do not publish MQTT commands.

## What To Read

Read:

- `host/config.yaml` if present, otherwise `host/config.example.yaml`
- `esp32/plant_watering_device/config.h` if present, otherwise `config.example.h`
- `.gitignore` only if checking whether private configs are ignored
- `README.md` when the user asks how to set up or upload

## Checks

Verify:

- `host` MQTT `device_id` matches ESP32 `DEVICE_ID`
- `MQTT_HOST` is not `localhost` or `127.0.0.1` for ESP32; it should be the host machine LAN IP
- `MQTT_PORT` matches Host MQTT port, usually `1883`
- `safety.dry_run` status is understood before expecting real pump commands
- private config files are not meant to be committed
- `config.h` lives beside `plant_watering_device.ino`

## Report

Use a concise checklist:

- OK
- Warning
- Needs manual edit

For needed edits, show the exact file and field/macro, but do not modify it.

If the user asks to apply changes, explain that config edits are outside this read-only skill and should be handled as a separate explicit edit request.
