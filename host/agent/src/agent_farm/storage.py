from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    enriched = {"recorded_at": iso_now(), **record}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(enriched, ensure_ascii=False, sort_keys=True))
        handle.write("\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                records.append(value)
    return records


def tail(records: Iterable[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    items = list(records)
    if limit <= 0:
        return []
    return items[-limit:]


def parse_recorded_at(record: dict[str, Any]) -> datetime | None:
    raw = record.get("recorded_at")
    if not isinstance(raw, str):
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def recent_pump_commands(data_dir: Path, since: datetime) -> list[dict[str, Any]]:
    commands = read_jsonl(data_dir / "commands.jsonl")
    recent: list[dict[str, Any]] = []
    for command in commands:
        if command.get("action") != "pump":
            continue
        recorded_at = parse_recorded_at(command)
        if recorded_at is None or recorded_at < since:
            continue
        recent.append(command)
    return recent
