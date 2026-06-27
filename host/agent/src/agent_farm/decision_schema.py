from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator


Action = Literal["no_action", "water", "alert"]
AlertLevel = Literal["info", "warning", "critical"]


class Decision(BaseModel):
    action: Action
    reason: str = Field(min_length=1)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    duration_ms: int | None = Field(default=None, ge=1)
    alert_level: AlertLevel | None = None

    @field_validator("duration_ms")
    @classmethod
    def duration_only_for_water(cls, value: int | None, info: Any) -> int | None:
        action = info.data.get("action")
        if action != "water":
            return None
        return value


def extract_json_object(text: str) -> dict[str, Any]:
    start = text.find("{")
    if start < 0:
        raise ValueError("No JSON object found in Claude output")

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                raw = text[start : index + 1]
                parsed = json.loads(raw)
                if not isinstance(parsed, dict):
                    raise ValueError("Claude JSON output must be an object")
                return parsed
    raise ValueError("Unclosed JSON object in Claude output")


def parse_decision(text: str) -> Decision:
    data = extract_json_object(text)
    if "decision" in data and "action" not in data:
        data["action"] = data.pop("decision")
    try:
        return Decision.model_validate(data)
    except ValidationError as error:
        raise ValueError(f"Invalid Claude decision JSON: {error}") from error
