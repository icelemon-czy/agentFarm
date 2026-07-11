---
name: plant-log-review
description: "Read-only AgentFarm log analysis. Use when the user asks what happened recently, whether watering occurred, why the Agent did or did not water, what safety gate blocked, whether telemetry looks abnormal, or wants a summary of host/data JSONL logs."
---

# Plant Log Review Skill

Use this skill to review AgentFarm runtime history from local JSONL files.

This skill is read-only. Do not publish MQTT commands, do not edit logs, and do not trigger hardware.

## What To Read

Read only files under `host/data/`, especially:

- `telemetry.jsonl`: sensor readings over time
- `runs.jsonl`: Agent context and final results
- `decisions.jsonl`: Claude decisions and parsing output
- `safety.jsonl`: safety gate allow/block results
- `commands.jsonl`: commands the Host attempted to send
- `acks.jsonl`: ESP32 acknowledgements

Missing files mean no recorded data yet; report that directly.

## Review Focus

Summarize:

- latest telemetry and whether it is stale
- recent watering attempts and whether they produced ACKs
- `safety.reason` values such as `dry_run`, `low_water_level`, `stale_telemetry`, `cooldown_active`, `daily_limit_reached`
- sensor trends for `soil_percent`, `water_level`, temperature, humidity, light
- signs of malfunction: missing telemetry, invalid JSON, repeated alerts, pump state stuck on, low water, or no ACKs

## Output

Start with the practical answer first, then include evidence:

- time window reviewed
- files read
- key findings
- recommended next checks

Do not claim live hardware status unless you actually performed a read-only MQTT check during the current task.
