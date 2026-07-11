from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

from .claude_cli_adapter import call_claude, skill_path
from .decision_schema import Decision, parse_decision
from .mqtt_client import AgentMqttClient
from .safety_gate import SafetyResult, evaluate_decision
from .settings import RuntimeSettings, load_settings
from .storage import append_jsonl, read_jsonl, tail


def _decode_status(payload: str | None) -> str | None:
    if payload is None:
        return None
    text = payload.strip()
    return text or None


def _age_seconds(recorded_at: datetime) -> float:
    return (datetime.now(timezone.utc) - recorded_at).total_seconds()


def _read_telemetry(client: AgentMqttClient, settings: RuntimeSettings) -> dict[str, Any] | None:
    message = client.read_retained(
        settings.mqtt.topics.telemetry,
        timeout_seconds=settings.mqtt.retained_message_seconds,
    )
    if message is None:
        return None
    received_at = datetime.now(timezone.utc)
    telemetry = message.json()
    telemetry["_received_at"] = received_at.isoformat()
    telemetry["_age_seconds"] = _age_seconds(received_at)
    append_jsonl(settings.data_dir / "telemetry.jsonl", telemetry)
    return telemetry


def _read_status(client: AgentMqttClient, settings: RuntimeSettings) -> str | None:
    message = client.read_retained(
        settings.mqtt.topics.status,
        timeout_seconds=settings.mqtt.retained_message_seconds,
    )
    return _decode_status(message.payload if message else None)


def _recent_context(settings: RuntimeSettings) -> list[dict[str, Any]]:
    return tail(read_jsonl(settings.data_dir / "commands.jsonl"), 8)


def _context(
    settings: RuntimeSettings,
    telemetry: dict[str, Any] | None,
    status: str | None,
) -> dict[str, Any]:
    return {
        "device_status": status,
        "telemetry": telemetry,
        "plant": settings.plant,
        "safety": {
            "dry_run": settings.safety.dry_run,
            "max_pump_duration_ms": settings.safety.max_pump_duration_ms,
            "default_pump_duration_ms": settings.safety.default_pump_duration_ms,
            "min_water_level": settings.safety.min_water_level,
            "min_interval_minutes": settings.safety.min_interval_minutes,
            "max_daily_waterings": settings.safety.max_daily_waterings,
        },
        "recent_pump_commands": _recent_context(settings),
        "skill_path": str(skill_path(settings.project_root)),
    }


def _fallback_decision(reason: str) -> Decision:
    return Decision(action="alert", alert_level="warning", reason=reason, confidence=0.0)


def run_once(settings: RuntimeSettings, skip_claude: bool = False) -> int:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    client = AgentMqttClient(settings.mqtt)

    telemetry: dict[str, Any] | None = None
    status: str | None = None
    claude_output: str | None = None

    try:
        telemetry = _read_telemetry(client, settings)
        status = _read_status(client, settings)
    except Exception as error:
        decision = _fallback_decision(f"Failed to read MQTT state: {error}")
        safety_result = evaluate_decision(decision, telemetry, status, settings)
        append_jsonl(settings.data_dir / "runs.jsonl", {"decision": decision.model_dump(), "safety": safety_result.to_dict()})
        print(json.dumps({"decision": decision.model_dump(), "safety": safety_result.to_dict()}, ensure_ascii=False))
        return 2

    context = _context(settings, telemetry, status)
    append_jsonl(settings.data_dir / "runs.jsonl", {"stage": "context", "context": context})

    if skip_claude:
        decision = _fallback_decision("skip_claude enabled; no hardware action will be taken")
    else:
        try:
            claude_output = call_claude(settings, context)
            decision = parse_decision(claude_output)
        except Exception as error:
            decision = _fallback_decision(f"Claude decision failed: {error}")

    append_jsonl(
        settings.data_dir / "decisions.jsonl",
        {
            "decision": decision.model_dump(),
            "claude_output": claude_output,
        },
    )

    safety_result: SafetyResult = evaluate_decision(decision, telemetry, status, settings)
    append_jsonl(settings.data_dir / "safety.jsonl", safety_result.to_dict())

    ack: dict[str, Any] | None = None
    if safety_result.allowed and safety_result.command is not None:
        command = safety_result.command
        payload = command.payload()
        append_jsonl(
            settings.data_dir / "commands.jsonl",
            {
                "command_id": command.command_id,
                "action": command.action,
                "duration_ms": command.duration_ms,
                "payload": payload,
            },
        )
        ack_message = client.publish_and_wait_ack(
            payload,
            command_id=command.command_id,
            timeout_seconds=settings.mqtt.ack_seconds,
        )
        ack = ack_message.json() if ack_message else {"command_id": command.command_id, "received": False}
        append_jsonl(settings.data_dir / "acks.jsonl", ack)

    result = {
        "status": status,
        "decision": decision.model_dump(),
        "safety": safety_result.to_dict(),
        "ack": ack,
    }
    append_jsonl(settings.data_dir / "runs.jsonl", {"stage": "complete", "result": result})
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if decision.action != "alert" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one AgentFarm watering decision tick.")
    parser.add_argument("--skip-claude", action="store_true", help="Do not call Claude; emit an alert decision.")
    args = parser.parse_args(argv)
    return run_once(load_settings(), skip_claude=args.skip_claude)


if __name__ == "__main__":
    sys.exit(main())
