from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from .mqtt_client import AgentMqttClient
from .settings import load_settings


def main() -> int:
    settings = load_settings()
    client = AgentMqttClient(settings.mqtt)
    topic = "plant/smoke/loopback"
    payload = json.dumps(
        {
            "source": "agentfarm-smoke-test",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        },
        sort_keys=True,
    )
    message = client.smoke_loopback(topic, payload, timeout_seconds=4)
    if message is None:
        print("MQTT smoke test failed: no loopback message received", file=sys.stderr)
        return 1
    print(f"MQTT smoke test ok: {message.topic} {message.payload}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
