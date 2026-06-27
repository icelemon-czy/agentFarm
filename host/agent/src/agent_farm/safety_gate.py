from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any

from .decision_schema import Decision
from .settings import RuntimeSettings
from .storage import recent_pump_commands, utc_now


@dataclass(frozen=True)
class Command:
    command_id: str
    action: str
    duration_ms: int | None = None
    value: str | None = None

    def payload(self) -> str:
        parts = [f"id={self.command_id}", f"action={self.action}"]
        if self.duration_ms is not None:
            parts.append(f"duration_ms={self.duration_ms}")
        if self.value is not None:
            parts.append(f"value={self.value}")
        return ";".join(parts)


@dataclass(frozen=True)
class SafetyResult:
    allowed: bool
    reason: str
    command: Command | None = None
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.command is not None:
            data["command_payload"] = self.command.payload()
        return data


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def evaluate_decision(
    decision: Decision,
    telemetry: dict[str, Any] | None,
    status: str | None,
    settings: RuntimeSettings,
) -> SafetyResult:
    safety = settings.safety
    if decision.action != "water":
        return SafetyResult(allowed=False, reason=f"decision:{decision.action}")

    if telemetry is None:
        return SafetyResult(allowed=False, reason="missing_telemetry")

    if safety.require_device_online and status != "online":
        return SafetyResult(allowed=False, reason=f"device_not_online:{status or 'unknown'}")

    age = _number(telemetry.get("_age_seconds"))
    if age is None or age > safety.max_telemetry_age_seconds:
        return SafetyResult(allowed=False, reason=f"stale_telemetry:{age}")

    water_level = _number(telemetry.get("water_level"))
    if water_level is None or water_level <= safety.min_water_level:
        return SafetyResult(allowed=False, reason=f"low_water_level:{water_level}")

    duration = decision.duration_ms or safety.default_pump_duration_ms
    if duration <= 0:
        return SafetyResult(allowed=False, reason=f"invalid_duration:{duration}")
    if duration > safety.max_pump_duration_ms:
        return SafetyResult(allowed=False, reason=f"duration_too_long:{duration}")

    now = utc_now()
    cooldown_since = now - timedelta(minutes=safety.min_interval_minutes)
    recent_cooldown = recent_pump_commands(settings.data_dir, cooldown_since)
    if recent_cooldown:
        return SafetyResult(allowed=False, reason="cooldown_active")

    day_since = now - timedelta(hours=24)
    recent_day = recent_pump_commands(settings.data_dir, day_since)
    if len(recent_day) >= safety.max_daily_waterings:
        return SafetyResult(allowed=False, reason="daily_limit_reached")

    command_id = f"water-{now.strftime('%Y%m%dT%H%M%SZ')}"
    command = Command(command_id=command_id, action="pump", duration_ms=duration)
    if safety.dry_run:
        return SafetyResult(allowed=False, reason="dry_run", command=command, dry_run=True)
    return SafetyResult(allowed=True, reason="ok", command=command, dry_run=False)
