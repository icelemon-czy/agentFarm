from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from typing import Any

try:
    import paho.mqtt.client as mqtt
except ImportError as error:  # pragma: no cover
    raise RuntimeError("Install dependencies with ./bin/setup_venv.sh first") from error

from .settings import MqttSettings


@dataclass(frozen=True)
class MqttMessage:
    topic: str
    payload: str
    retained: bool

    def json(self) -> dict[str, Any]:
        value = json.loads(self.payload)
        if not isinstance(value, dict):
            raise ValueError(f"Expected JSON object on {self.topic}")
        return value


def _client(client_id: str) -> mqtt.Client:
    try:
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    except AttributeError:
        return mqtt.Client(client_id=client_id)


class AgentMqttClient:
    def __init__(self, settings: MqttSettings):
        self.settings = settings

    def read_retained(self, topic: str, timeout_seconds: float) -> MqttMessage | None:
        event = threading.Event()
        found: list[MqttMessage] = []
        client = _client(f"{self.settings.client_id}-read")

        def on_connect(client_obj: mqtt.Client, userdata: Any, flags: Any, reason: Any, properties: Any = None) -> None:
            client_obj.subscribe(topic, qos=self.settings.qos)

        def on_message(client_obj: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
            found.append(
                MqttMessage(
                    topic=msg.topic,
                    payload=msg.payload.decode("utf-8", errors="replace"),
                    retained=bool(msg.retain),
                )
            )
            event.set()

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect(self.settings.host, self.settings.port, self.settings.keepalive_seconds)
        client.loop_start()
        event.wait(timeout_seconds)
        client.loop_stop()
        client.disconnect()
        return found[-1] if found else None

    def publish_and_wait_ack(
        self,
        payload: str,
        command_id: str,
        timeout_seconds: float,
    ) -> MqttMessage | None:
        event = threading.Event()
        ack_messages: list[MqttMessage] = []
        client = _client(f"{self.settings.client_id}-cmd")

        def on_connect(client_obj: mqtt.Client, userdata: Any, flags: Any, reason: Any, properties: Any = None) -> None:
            client_obj.subscribe(self.settings.topics.ack, qos=self.settings.qos)

        def on_message(client_obj: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
            text = msg.payload.decode("utf-8", errors="replace")
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return
            if parsed.get("command_id") == command_id:
                ack_messages.append(MqttMessage(msg.topic, text, bool(msg.retain)))
                event.set()

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect(self.settings.host, self.settings.port, self.settings.keepalive_seconds)
        client.loop_start()
        result = client.publish(self.settings.topics.command, payload, qos=self.settings.qos, retain=False)
        result.wait_for_publish(timeout=timeout_seconds)
        event.wait(timeout_seconds)
        client.loop_stop()
        client.disconnect()
        return ack_messages[-1] if ack_messages else None

    def smoke_loopback(self, topic: str, payload: str, timeout_seconds: float = 4) -> MqttMessage | None:
        event = threading.Event()
        messages: list[MqttMessage] = []
        client = _client(f"{self.settings.client_id}-smoke")

        def on_connect(client_obj: mqtt.Client, userdata: Any, flags: Any, reason: Any, properties: Any = None) -> None:
            client_obj.subscribe(topic, qos=self.settings.qos)
            client_obj.publish(topic, payload, qos=self.settings.qos, retain=False)

        def on_message(client_obj: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
            messages.append(
                MqttMessage(
                    topic=msg.topic,
                    payload=msg.payload.decode("utf-8", errors="replace"),
                    retained=bool(msg.retain),
                )
            )
            event.set()

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect(self.settings.host, self.settings.port, self.settings.keepalive_seconds)
        client.loop_start()
        event.wait(timeout_seconds)
        client.loop_stop()
        client.disconnect()
        return messages[-1] if messages else None
