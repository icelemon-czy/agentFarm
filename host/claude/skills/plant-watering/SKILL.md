# Plant Watering Skill

Use this skill when deciding whether the plant watering agent should take a watering action.

You are not allowed to operate hardware directly. You only return a JSON decision. The Python
safety gate and ESP32 firmware decide whether a hardware command is actually allowed.

## Input

The prompt will include:

- latest telemetry from the ESP32
- device status
- plant configuration
- safety configuration
- recent watering history

## Output

Return exactly one JSON object, with no markdown and no prose outside the JSON:

```json
{
  "action": "no_action",
  "reason": "Soil moisture is within the configured target range.",
  "confidence": 0.82
}
```

Allowed actions:

- `no_action`: do not water now.
- `water`: watering is recommended.
- `alert`: user attention is needed.

For `water`, include `duration_ms`:

```json
{
  "action": "water",
  "duration_ms": 1000,
  "reason": "Soil moisture is below target and water level is sufficient.",
  "confidence": 0.78
}
```

For `alert`, include `alert_level` as `info`, `warning`, or `critical`:

```json
{
  "action": "alert",
  "alert_level": "warning",
  "reason": "Water level is too low for safe watering.",
  "confidence": 0.91
}
```

## Decision Rules

- Prefer `no_action` unless telemetry clearly supports watering.
- Recommend `water` only when soil moisture is below target and water level is sufficient.
- Never recommend a duration above the configured max pump duration.
- Use the configured default duration when unsure.
- Use `alert` for stale telemetry, offline device status, failed sensor reads, low water level,
  or conflicting readings.
- Keep the reason short, concrete, and grounded in the supplied telemetry.
