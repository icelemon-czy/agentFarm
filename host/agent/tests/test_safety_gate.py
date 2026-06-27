from pathlib import Path

from agent_farm.decision_schema import Decision
from agent_farm.safety_gate import evaluate_decision
from agent_farm.settings import load_settings


ROOT = Path(__file__).resolve().parents[2]


def _settings():
    return load_settings(ROOT)


def test_dry_run_blocks_publish_but_builds_command():
    settings = _settings()
    decision = Decision(action="water", duration_ms=1000, reason="dry", confidence=0.8)
    telemetry = {"_age_seconds": 1, "water_level": 3.0}

    result = evaluate_decision(decision, telemetry, "online", settings)

    assert result.allowed is False
    assert result.dry_run is True
    assert result.command is not None
    assert "action=pump" in result.command.payload()


def test_low_water_blocks_pump():
    settings = _settings()
    decision = Decision(action="water", duration_ms=1000, reason="dry", confidence=0.8)
    telemetry = {"_age_seconds": 1, "water_level": 1.0}

    result = evaluate_decision(decision, telemetry, "online", settings)

    assert result.allowed is False
    assert result.reason.startswith("low_water_level")


def test_too_long_duration_blocks_pump():
    settings = _settings()
    decision = Decision(action="water", duration_ms=9999, reason="dry", confidence=0.8)
    telemetry = {"_age_seconds": 1, "water_level": 3.0}

    result = evaluate_decision(decision, telemetry, "online", settings)

    assert result.allowed is False
    assert result.reason.startswith("duration_too_long")
