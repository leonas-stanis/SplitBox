"""Backend MQTT client for SplitBox."""

from __future__ import annotations

import json
import logging
import os
import ssl
from dataclasses import dataclass
from typing import Any, Callable

import paho.mqtt.client as mqtt

logger = logging.getLogger("splitbox.mqtt")


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int = 8883
    username: str | None = None
    password: str | None = None
    ca_certs: str | None = None
    device_id: str = "pi5"

    @classmethod
    def from_env(cls) -> "MqttConfig":
        return cls(
            host=os.environ.get("MQTT_HOST", "").strip(),
            port=int(os.environ.get("MQTT_PORT", "8883")),
            username=os.environ.get("MQTT_USERNAME") or None,
            password=os.environ.get("MQTT_PASSWORD") or None,
            ca_certs=os.environ.get("MQTT_CA_CERT") or None,
            device_id=os.environ.get("MQTT_DEVICE_ID", "pi5").strip() or "pi5",
        )


class MqttService:
    def __init__(
        self,
        config: MqttConfig,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.config = config
        self.on_event = on_event
        self.client: mqtt.Client | None = None

    @property
    def load_topic(self) -> str:
        return f"splitbox/device/{self.config.device_id}/load"

    @property
    def event_topic(self) -> str:
        return f"splitbox/device/{self.config.device_id}/event"

    @property
    def is_connected(self) -> bool:
        return bool(self.client and self.client.is_connected())

    def start(self) -> None:
        if not self.config.host:
            logger.warning("MQTT disabled: MQTT_HOST is not set")
            return

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"splitbox-server-{self.config.device_id}",
            protocol=mqtt.MQTTv311,
        )
        if self.config.username:
            client.username_pw_set(self.config.username, self.config.password)
        client.tls_set(
            ca_certs=self.config.ca_certs,
            tls_version=ssl.PROTOCOL_TLS,
        )
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

        self.client = client
        logger.info("Connecting to MQTT %s:%s", self.config.host, self.config.port)
        client.connect_async(self.config.host, self.config.port, keepalive=60)
        client.loop_start()

    def stop(self) -> None:
        if self.client is not None:
            self.client.disconnect()
            self.client.loop_stop()
            self.client = None

    def publish_load(self, payload: dict) -> bool:
        if not self.is_connected or self.client is None:
            logger.warning("MQTT publish skipped: not connected")
            return False

        info = self.client.publish(
            self.load_topic,
            json.dumps(payload, separators=(",", ":")),
            qos=1,
            retain=True,
        )
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.error("MQTT publish failed with code %s", info.rc)
            return False
        return True

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            logger.error("MQTT connection refused: %s", reason_code)
            return
        logger.info("MQTT connected")
        client.subscribe(self.event_topic, qos=1)
        logger.info("Subscribed to %s", self.event_topic)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            logger.warning("MQTT disconnected: %s", reason_code)

    def _on_message(self, client, userdata, message) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Invalid MQTT payload: %s", exc)
            return
        logger.info("MQTT event on %s: %s", message.topic, payload)
        if self.on_event is not None:
            try:
                self.on_event(message.topic, payload)
            except Exception:
                logger.exception("MQTT event handler failed")
