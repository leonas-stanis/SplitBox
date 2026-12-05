"""USB encoder button test for the SplitBox arcade deck.

Run this on the Raspberry Pi 5:
    cd hardware
    uv run python button_test.py

K1 is expected as BTN_TRIGGER and K2 as BTN_THUMB. Press Ctrl+C to stop.
"""

from __future__ import annotations

import selectors
import time

try:
    from evdev import InputDevice, ecodes, list_devices
except ImportError as exc:
    raise SystemExit(
        "evdev is missing. Run this on the Pi with:\n"
        "  cd hardware\n"
        "  uv sync"
    ) from exc

# Verified with the SHANWAN Generic USB Joystick encoder:
# K1 -> BTN_TRIGGER (288), K2 -> BTN_THUMB (289).
BUTTONS = {
    ecodes.BTN_TRIGGER: "K1",
    ecodes.BTN_THUMB: "K2",
}
STATUS_INTERVAL = 2.0


def find_button_devices() -> list[InputDevice]:
    devices = []
    for path in list_devices():
        try:
            device = InputDevice(path)
        except OSError:
            continue

        keys = device.capabilities().get(ecodes.EV_KEY, [])
        codes = {item[0] if isinstance(item, tuple) else item for item in keys}
        if any(code in codes for code in BUTTONS):
            devices.append(device)
        else:
            device.close()
    return devices


def status_text(detected: dict[str, bool]) -> str:
    return " | ".join(
        f"{name}: {'detected' if detected[name] else 'waiting'}"
        for name in ("K1", "K2")
    )


def main() -> None:
    devices = find_button_devices()
    if not devices:
        print("No button input detected from K1 or K2.")
        print("No matching USB gamepad/button device was found.")
        print("Check the USB encoder, then run:")
        print("  lsusb")
        print("  ls -l /dev/input/event*")
        print("  groups")
        return

    print("Monitoring:")
    for device in devices:
        print(f"  {device.path}  {device.name}")

    detected = {"K1": False, "K2": False}
    selector = selectors.DefaultSelector()
    for device in devices:
        selector.register(device, selectors.EVENT_READ)

    print("Press K1 (BTN_TRIGGER) or K2 (BTN_THUMB). Ctrl+C to stop.")
    print(status_text(detected))

    last_status = time.monotonic()

    try:
        while True:
            events = selector.select(timeout=1.0)
            now = time.monotonic()

            if not events and now - last_status >= STATUS_INTERVAL:
                print(f"{status_text(detected)} | no input yet")
                last_status = now

            for key, _ in events:
                device = key.fileobj
                try:
                    for event in device.read():
                        if event.type != ecodes.EV_KEY:
                            continue

                        name = BUTTONS.get(event.code)
                        if name is None or event.value != 1:
                            continue

                        detected[name] = True
                        print(f"{name} detected")
                        last_status = now
                except OSError:
                    print(f"Device disconnected: {device.path}")
                    selector.unregister(device)
                    device.close()

            if not selector.get_map():
                print("No button devices left.")
                break
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        for device in devices:
            device.close()
        selector.close()

    print(f"K1 detected: {'yes' if detected['K1'] else 'no'}")
    print(f"K2 detected: {'yes' if detected['K2'] else 'no'}")


if __name__ == "__main__":
    main()
