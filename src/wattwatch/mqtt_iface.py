"""Optional MQTT publishing (paho-mqtt extra).

Without paho-mqtt installed the publisher reports ``enabled = False``
and every publish is a no-op, so the rest of WattWatch (simulator,
storage, HTTP API) works exactly the same with or without a broker.
"""
from __future__ import annotations

import json
from typing import Optional

try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - exercised when extra absent
    mqtt = None  # type: ignore[assignment]


class MqttPublisher:
    def __init__(self, host: str = "localhost", port: int = 1883,
                 topic: str = "wattwatch/readings", client_id: str = "wattwatch"):
        self.topic = topic
        self.enabled = mqtt is not None
        self._client = None
        if self.enabled:
            self._client = mqtt.Client(client_id=client_id)
            try:
                self._client.connect(host, port, keepalive=30)
                self._client.loop_start()
            except Exception:
                self.enabled = False
                self._client = None

    def publish_reading(self, row: dict) -> bool:
        """Publish one stored reading row as JSON; False when disabled."""
        if not self.enabled or self._client is None:
            return False
        self._client.publish(self.topic, json.dumps(row))
        return True

    def close(self) -> None:
        if self.enabled and self._client is not None:
            self._client.loop_stop()
            self._client.disconnect()
