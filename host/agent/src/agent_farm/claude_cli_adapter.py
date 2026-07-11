from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

from .settings import RuntimeSettings


def build_prompt(context: dict[str, Any]) -> str:
    context_json = json.dumps(context, ensure_ascii=False, indent=2, sort_keys=True)
    return f"""Use the local plant-watering skill.

Return exactly one JSON object and no markdown.

Context:
{context_json}
"""


def call_claude(settings: RuntimeSettings, context: dict[str, Any]) -> str:
    prompt = build_prompt(context)
    args = [settings.claude_bin, *settings.claude_args, prompt]
    completed = subprocess.run(
        args,
        cwd=settings.project_root,
        text=True,
        capture_output=True,
        timeout=settings.claude_timeout_seconds,
        check=False,
    )
    if completed.returncode != 0:
        command = " ".join(shlex.quote(part) for part in args[:2])
        raise RuntimeError(
            f"Claude CLI failed via {command}: {completed.stderr.strip() or completed.stdout.strip()}"
        )
    return completed.stdout.strip()


def skill_path(root: Path) -> Path:
    return root / ".claude" / "skills" / "plant-watering" / "SKILL.md"
