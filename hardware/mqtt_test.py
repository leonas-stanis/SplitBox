"""Standalone MQTT test for the Pi, independent of the timer code.

Run on the Raspberry Pi:
    cd hardware
    uv run python mqtt_test.py

Click "Send to Pi 5" in the web app and this prints the loaded route.
Press Ctrl+C to stop.
"""

from __future__ import annotations

import argparse
import time

from mqtt_client import MqttBridge


def main() -> None:
    parser = argparse.ArgumentParser(description="Test the SplitBox Pi MQTT bridge")
    parser.add_argument(
        "--publish-test",
        action="store_true",
        help="publish a test event after connecting",
    )
    args = parser.parse_args()

    bridge = MqttBridge()
    bridge.start()

    print("MQTT test started.")
    print("Click 'Send to Pi 5' in the web app to load a category.")
    print("Press Ctrl+C to stop.")

    if args.publish_test:
        queued = bridge.publish_run(
            {
                "type": "mqtt_test",
                "source": "pi",
                "message": "standalone connectivity test",
            }
        )
        print("Test event published." if queued else "Test event queued for reconnect.")

    last_route = None
    last_connected = None

    try:
        while True:
            if bridge.connected != last_connected:
                last_connected = bridge.connected
                print("MQTT connected." if last_connected else "MQTT disconnected.")

            route = bridge.route
            if route is not last_route:
                last_route = route
                if route is None:
                    print("No route loaded.")
                else:
                    splits = route.get("splits", [])
                    print(
                        f"Route loaded: {route.get('game_name', '')} / "
                        f"{route.get('category_name', '')} "
                        f"({len(splits)} splits, category {route.get('category_id')})"
                    )
                    for index, split in enumerate(splits, start=1):
                        print(f"  {index:02d}. {split.get('name', '')}")

            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()
