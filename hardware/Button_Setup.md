# SplitBox Button Setup

This folder contains the USB arcade-button test for the Raspberry Pi 5.
The buttons are part of the SJ@JX zero-delay USB encoder board; they are USB
HID devices, not GPIO buttons.

## Button mapping

| Hardware input | Encoder port | Linux event code | Software role |
| :--- | :--- | :--- | :--- |
| Arcade Button 1 | K1 | `BTN_TRIGGER` (288) | Start / split |
| Arcade Button 2 | K2 | `BTN_THUMB` (289) | Reset hold |

Verified against the SHANWAN Generic USB Joystick encoder. The encoder uses
`BTN_TRIGGER` for K1 and `BTN_THUMB` for K2, not `BTN_THUMB`/`BTN_THUMB2`.

`button_test.py` only detects the buttons. The 2.5-second reset hold is part of
the later timer integration, not this test.

## Pi setup

Plug the encoder board into a USB port on the Pi 5, then install the build
tools and Python input library:

```bash
sudo apt update
sudo apt install -y python3-dev build-essential evtest
cd ~/SplitBox/hardware
uv sync
```

`uv sync` installs `evdev`, which reads Linux input events.

Make sure your user can read input devices:

```bash
sudo usermod -aG input "$USER"
sudo reboot
```

After reconnecting, check that the encoder appears:

```bash
lsusb
ls -l /dev/input/js* /dev/input/event*
cat /proc/bus/input/devices
groups
```

## Run

```bash
cd ~/SplitBox/hardware
uv run python button_test.py
```

Expected output:

```text
Monitoring:
  /dev/input/event3  SJ@JX ...
Press K1 (BTN_TRIGGER) or K2 (BTN_THUMB). Ctrl+C to stop.
K1: waiting | K2: waiting
K1 detected
K2 detected
```

If no events arrive, it prints a waiting status every two seconds. Press
`Ctrl+C` to stop and print which buttons were detected.

## If the buttons do not appear

Run `evtest` and select the encoder device:

```bash
sudo evtest
```

Press K1 and K2 and note the event codes. If the encoder reports different
codes, update `BUTTONS` in `button_test.py`, for example:

```python
BUTTONS = {
    ecodes.BTN_TRIGGER: "K1",
    ecodes.BTN_THUMB: "K2",
}
```

Common causes:

- The encoder is not plugged in or is in a different USB port.
- Your user is not in the `input` group.
- The encoder exposes keyboard keys rather than gamepad buttons; use `evtest`
  to confirm the actual codes.
- Another process is grabbing the input device.

Do not wire K1/K2 directly to GPIO pins; the encoder board handles the buttons
over USB.
