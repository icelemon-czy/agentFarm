from pathlib import Path

from agent_farm.claude_cli_adapter import skill_path
from agent_farm.settings import load_settings


HOST_ROOT = Path(__file__).resolve().parents[2]


def test_project_root_is_separate_from_host_root():
    settings = load_settings(HOST_ROOT)

    assert settings.root == HOST_ROOT
    assert settings.project_root == HOST_ROOT.parent
    assert skill_path(settings.project_root) == HOST_ROOT.parent / ".claude" / "skills" / "plant-watering" / "SKILL.md"
