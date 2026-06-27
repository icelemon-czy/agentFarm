#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

export PYTHONPATH="${ROOT}/agent/src"
exec "${ROOT}/.venv/bin/python" -m agent_farm.mqtt_smoke_test "$@"
