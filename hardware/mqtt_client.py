"""Pi MQTT bridge for loading a category route and publishing finished runs."""

from __future__ import annotations

import json
import logging
import os
import ssl
import threading
from typing import Any

import paho.mqtt.client as mqtt

logger = logging.getLogger("splitbox.pi.mqtt")


class MqttBridge:
    def __init__(self) -> None:
        self.host = os.environ.get("MQTT_HOST", "mqtt.splitboxtimer.fit")
        self.port = int(os.environ.get("MQTT_PORT", "8883"))
        self.username = os.environ.get("MQTT_USERNAME", "splitbox-pi5")
        self.password = os.environ.get("MQTT_PASSWORD", "")
        self.ca_certs = os.environ.get(
            "MQTT_CA_CERT",
            "/etc/ssl/certs/ca-certificates.crt",
        )
        self.device_id = os.environ.get("MQTT_DEVICE_ID", "pi5")
        self.client: mqtt.Client | None = None
        self.route: dict[str, Any] | None = None
        self.pending_runs: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    @property
    def load_topic(self) -> str:
        return f"splitbox/device/{self.device_id}/load"

    @property
    def event_topic(self) -> str:
        return f"splitbox/device/{self.device_id}/event"

    @property
    def connected(self) -> bool:
        return bool(self.client and self.client.is_connected())

    def start(self) -> None:
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"splitbox-pi-{self.device_id}",
            protocol=mqtt.MQTTv311,
        )
        client.username_pw_set(self.username, self.password)
        client.tls_set(ca_certs=self.ca_certs, tls_version=ssl.PROTOCOL_TLS)
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

        self.client = client
        client.connect_async(self.host, self.port, keepalive=60)
        client.loop_start()
        logger.info("Connecting to MQTT %s:%s", self.host, self.port)

    def stop(self) -> None:
        if self.client is not None:
            self.client.disconnect()
            self.client.loop_stop()
            self.client = None

    def publish_run(self, payload: dict[str, Any]) -> bool:
        with self._lock:
            if not self.connected or self.client is None:
                self.pending_runs.append(payload)
                return False

            info = self.client.publish(
                self.event_topic,
                json.dumps(payload, separators=(",", ":")),
                qos=1,
            )
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                self.pending_runs.append(payload)
                return False
            return True

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            logger.error("MQTT connection refused: %s", reason_code)
            return

        logger.info("MQTT connected")
        client.subscribe(self.load_topic, qos=1)
        logger.info("Subscribed to %s", self.load_topic)

        with self._lock:
            pending = self.pending_runs
            self.pending_runs = []
        for payload in pending:
            self.publish_run(payload)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            logger.warning("MQTT disconnected: %s", reason_code)

    def _on_message(self, client, userdata, message) -> None:
        if message.topic != self.load_topic:
            return

        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Invalid route payload: %s", exc)
            return

        if not isinstance(payload, dict) or not payload.get("splits"):
            logger.warning("Ignoring route without splits")
            return

        with self._lock:
            self.route = payload

        logger.info(
            "Loaded route %s (%s splits)",
            payload.get("category_name"),
            len(payload["splits"]),
        )
