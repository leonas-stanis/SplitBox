<p align="center">
  <img src="static/icons/splitbox-banner.png" alt="SplitBox — hardware-backed speedrunning timer" width="100%">
</p>

# SplitBox: IoT Speedrunning & Session Timer

A hardware-backed, cloud-connected speedrunning timer built for the DkIT Software Development IoT module (2026-27). This project pairs a Raspberry Pi 5 with a simplified arcade-style dual-button control deck and an SPI display, communicating securely via MQTT over TLS with a FastAPI cloud backend hosted on AWS.

---

## 1. Web App Prototype (Current Milestone)

The current build is a working FastAPI + SQLite web app. It covers the full
single-user flow before the cloud and hardware stages are connected:

- Register, sign in and keep a signed-cookie session.
- Add games, then open a game page to create categories.
- Build each category's ordered split route with optional target times.
- Time attempts with a LiveSplit-style start / split / undo / reset timer.
- Compare live pace against the personal best (or target splits).
- Save completed runs, show PB badges and delete run history.
- Queue a category for the Pi 5 with a template hand-off button.

### Run it

The app is managed with `uv`, matching the class setup:

```bash
uv sync
uv run fastapi dev main.py
```

Open <http://127.0.0.1:8000>. `fastapi dev` reloads on file changes.

On startup the app creates `splitbox.db` and, if `SECRET_KEY` is not set, a
local `.secret_key` for signing session cookies. Both are ignored by git. The
tables can also be created directly with:

```bash
uv run python init_db.py
```

### Main flow

1. Create an account on `/register`.
2. Add a game on the dashboard — the whole game card opens its page.
3. Add a category on the game page — it opens the category page.
4. Add the ordered splits on the category page.
5. Click **Open timer**, then **Send to Pi 5** when you are ready to hand off.

### Timer shortcuts

| Key | Action |
| :-- | :-- |
| `Space` | Start the attempt / record the next split |
| `Backspace` | Undo the last split |
| `R` | Reset the current attempt |

### Pi 5 hand-off (template)

The **Send to Pi 5** button on the category and timer pages calls
`POST /api/categories/{id}/send-to-pi`. For now the endpoint returns the
category payload and logs it to the server console. It is the seam for the MQTT
over TLS publisher that will drive the Raspberry Pi 5 deck.

### Project layout

```text
main.py              # FastAPI routes for pages and JSON endpoints
auth.py              # session-backed current-user dependencies
security.py          # PBKDF2 password hashing and local secret handling
database.py          # SQLite engine, session factory and Base
models.py            # User / Game / Category / Split / Run / RunSplit
schemas.py           # run-save and Pi 5 payload schemas
formatters.py        # clock, delta and target-time parsing
database/schema.sql  # generated SQLite schema
init_db.py           # create the database from the models
templates/           # Jinja pages (landing, auth, library, game, category, timer)
static/              # SplitBox styles and timer JavaScript
hardware/            # Pi 5 display, button and local timer tests
  display_test.py
  button_test.py
  timer_test.py
  pyproject.toml     # Pi-side luma.lcd, spidev, evdev and rpi-lgpio dependencies
```

---

## 2. Raspberry Pi 5 Hardware Setup

The `hardware/` folder contains three local tests, in order of complexity:

| File | Purpose |
| :--- | :--- |
| `display_test.py` | SPI LCD display smoke test. |
| `button_test.py` | USB encoder K1/K2 detection test. |
| `timer_test.py` | Combined display + button local timer. |

All three run on the Pi in their own `hardware/.venv`; the web app does not
import them.

### Pi prerequisites

Install the build tools, display/input dependencies and `evtest`:

```bash
sudo apt update
sudo apt install -y swig build-essential python3-dev liblgpio-dev evtest
```

Install `uv` if it is not already present:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Enable SPI and add your user to the device groups:

```bash
sudo raspi-config nonint do_spi 0
sudo usermod -aG spi,gpio,input "$USER"
sudo reboot
```

After reconnecting:

```bash
ls -l /dev/spidev0.0
groups
```

The SPI device must exist, and `spi`, `gpio` and `input` should appear in your
groups.

### Display test

Wire the Waveshare 2.4" ILI9341 display:

| Screen pin | Pi 5 pin | GPIO / function |
| :--- | :--- | :--- |
| VCC | 1 | 3.3V |
| GND | 6 | Ground |
| DIN | 19 | MOSI / GPIO10 |
| CLK | 23 | SCLK / GPIO11 |
| CS | 24 | CE0 / GPIO8 |
| DC | 22 | GPIO25 |
| RST | 13 | GPIO27 |
| BL | 17 | 3.3V |

The backlight is wired to 3.3V, so it is always on.

```bash
cd ~/SplitBox/hardware
uv sync
uv run python display_test.py
```

The standalone display test is portrait: the panel is configured as
`width=320, height=240, rotate=1`, giving a logical 240x320 display. It runs
green from `0.0` to `5.0`, gold from `5.0` to `10.0`, then flashes between
`10.0` and `DONE`.

### Button test

The buttons are on the SJ@JX zero-delay USB encoder; they are USB HID devices,
not GPIO buttons.

| Hardware input | Encoder port | Linux event code | Software role |
| :--- | :--- | :--- | :--- |
| Arcade Button 1 | K1 | `BTN_TRIGGER` (288) | Start / split |
| Arcade Button 2 | K2 | `BTN_THUMB` (289) | Reset hold |

Verified against the SHANWAN Generic USB Joystick encoder. The encoder uses
`BTN_TRIGGER` for K1 and `BTN_THUMB` for K2.

Plug the encoder into a USB port, then:

```bash
cd ~/SplitBox/hardware
uv sync
uv run python button_test.py
```

Expected output:

```text
Monitoring:
  /dev/input/event3  SHANWAN Generic USB Joystick
Press K1 (BTN_TRIGGER) or K2 (BTN_THUMB). Ctrl+C to stop.
K1: waiting | K2: waiting
K1 detected
K2 detected
```

If the codes differ, identify them with:

```bash
sudo evtest
```

Select the encoder device, press each button, and update `BUTTONS` in
`button_test.py` if necessary.

### Combined local timer

`timer_test.py` combines the display and buttons into a local timer. It uses
landscape `320x240` mode (`rotate=0`) with the SplitBox beige/rainbow window
styling.

```bash
cd ~/SplitBox/hardware
uv sync
uv run python timer_test.py
```

| Control | Action |
| :--- | :--- |
| K1 while idle | Start the timer |
| K1 while running | Record a split; the fifth split ends the run |
| Hold K2 for 2.5 seconds | Reset to `00:00.000` with zero splits |
| `Ctrl+C` | Stop and release the display/devices |

The timer stops after five splits. K1 presses within 200 ms of an accepted
press are ignored to prevent bounce or a held button creating an accidental
split. If the final time beats the best time in the current script run, the
result is gold. Otherwise the green result flashes for three seconds. The display then returns to a fresh `00:00.000` timer, keeping
the best time for the next run. A K2 reset does not clear the best time.

The display shows elapsed time, split count, last split, best time, K2 hold
progress, and a `RESET` confirmation. If the screen is mounted upside down,
change `PANEL_ROTATE = 0` to `2` in `timer_test.py`.

### Hardware troubleshooting

**`Failed to build lgpio` / `cannot find -llgpio`**

```bash
sudo apt update
sudo apt install -y swig build-essential python3-dev liblgpio-dev
cd ~/SplitBox/hardware
rm -rf .venv
uv sync
```

**`SPI device not found`**

```bash
sudo raspi-config nonint do_spi 0
sudo reboot
ls -l /dev/spidev0.0
grep -nE 'spi|dtparam' /boot/firmware/config.txt
```

The config should contain `dtparam=spi=on`.

**The display stays blank**

- Check 3.3V power and ground.
- Check MOSI, SCLK, CE0, DC GPIO25 and RST GPIO27.
- Confirm `/dev/spidev0.0` exists.
- Confirm your user is in the `spi` and `gpio` groups.

**Colours look wrong**

If red and green are swapped, add `bgr=True` to the `ili9341(...)` call.

**Buttons are missing or mapped incorrectly**

- Confirm the USB encoder is in gamepad mode.
- Check `groups` and the `input` group.
- Use `sudo evtest` to confirm the actual codes.
- Do not wire K1/K2 to GPIO; the encoder handles them over USB.

The next hardware milestone is MQTT category loading and cloud sync.

---

## 3. System Architecture & Data Flow

```
                                [ AWS Cloud Infrastructure ]
                               +----------------------------+
                               |  Nginx Reverse Proxy       |
                               |  TLS/HTTPS Termination     |
                               +--------------+-------------+
                                              |
                                              v
+-----------------------+     MQTT / TLS    +-----------------------+
|  Hardware Timer Deck  | <===============> |  FastAPI Backend App  |
|  (Raspberry Pi 5)     |   (Port 8883)     |  (REST API & DB Sync) |
+-----------------------+                   +-----------+-----------+
                                                        |
                                                        v
                                            +-----------------------+
                                            | Encrypted PostgreSQL  |
                                            | (Runs/Splits/PBs)     |
                                            +-----------------------+
```

### Data Flow Pipeline
1. **IoT Edge Trigger:** The Raspberry Pi 5 receives input events via USB gamepad interface (SJ@JX Zero-Delay USB Encoder) driven by physical arcade buttons.
2. **Local Processing:** Button 1 triggers start/split events. Button 2 triggers a timer reset when held continuously for 2.5 seconds.
3. **Pub/Sub Transport:** Events are published over encrypted MQTT (`port 8883`) using TLS certificates and topic ACLs to the cloud broker.
4. **Cloud Processing:** The FastAPI backend consumes MQTT payloads, logs run metrics into the encrypted PostgreSQL database, and serves live telemetry to the web dashboard.

---

## 4. Bill of Materials (Zero-Solder Hardware Setup)

| Component | Specification | Interface & Wiring Method |
| :--- | :--- | :--- |
| **Single Board Controller** | Raspberry Pi 5 | Core hardware node running Python HID reader, SPI screen driver, and MQTT client. |
| **Display Module** | **Waveshare 2.4" LCD TFT Display Module** (240x320, ILI9341 Driver, SPI) | Connected directly to Pi 5 GPIO SPI header pins via Female-to-Female DuPont jumper cables. |
| **Control Interface** | **SJ@JX DIY Arcade Game Button & Joystick Kit** (Zero-Delay USB Encoder Board) | Buttons connect to yellow encoder board via quick-connect 2-pin cables; encoder plugs into Pi 5 USB port. |
| **Action Buttons (x2)** | 28mm Arcade Push Buttons (from SJ@JX kit) | Button 1 (Start/Split) and Button 2 (Reset Hold) wired to USB encoder ports. |
| **Hardware Resistors** | None required | Debouncing and signal stabilization handled by hardware encoder IC. |

---

## 5. Prototype Hardware Pin & Interface Mapping Guide

### Display Interface Mapping (Waveshare 2.4" TFT SPI)

| Screen Pin | Target Pi 5 Pin | Physical Pin # | Function / Signal |
| :--- | :--- | :--- | :--- |
| **VCC** | 3.3V Power | Pin 1 | Power Input (3.3V) |
| **GND** | Ground | Pin 6 | Ground |
| **DIN** | SPI MOSI | Pin 19 | `SPI0_MOSI` (Master Out Slave In) |
| **CLK** | SPI Clock | Pin 23 | `SPI0_SCLK` (Serial Clock) |
| **CS** | SPI Chip Select | Pin 24 | `SPI0_CE0` (Chip Enable 0) |
| **DC** | Data / Command | Pin 22 | `GPIO 25` (Data/Command Control) |
| **RST** | Display Reset | Pin 13 | `GPIO 27` (Hardware Reset) |
| **BL** | Backlight Control | Pin 17 | 3.3V Power / Backlight PWM |

### USB Arcade Controller Interface (SJ@JX Zero-Delay Board)

| Hardware Input | Encoder Interface Port | Pi 5 System Input | Software Role |
| :--- | :--- | :--- | :--- |
| **Arcade Button 1** | Terminal `K1` (2-Pin Harness) | USB HID Event / Gamepad `BTN_TRIGGER` | **Start / Split Action** |
| **Arcade Button 2** | Terminal `K2` (2-Pin Harness) | USB HID Event / Gamepad `BTN_THUMB` | **Reset Action** (2.5s continuous hold requirement) |
| **USB Out** | USB Type-A Port | Pi 5 USB 3.0 / 2.0 Host Port | Plug-and-Play USB Gamepad Device (`/dev/input/js0`) |

---

## 6. Security Architecture

- **Data in Transit:** All HTTP traffic will be enforced via TLS 1.3 / HTTPS through Nginx on AWS. IoT-to-server messaging will be strictly encrypted using MQTT over TLS (Port 8883) with mutual certificate verification.
- **Data at Rest:** The prototype stores salted PBKDF2-SHA256 password hashes and parameterized SQLAlchemy queries. The target deployment moves to encrypted PostgreSQL volumes.
- **Device & Channel Access:** MQTT brokers enforce strict Access Control Lists (ACLs) per client ID. API endpoints require JWT authentication.
- **Secret Management:** `SECRET_KEY` is read from the environment when provided; locally, a one-time `.secret_key` is generated and ignored by git. Future API keys, database URLs and MQTT credentials stay in environment variables (`.env`).

---

---

## 7. Roadmap

- Replace the SQLite prototype store with the encrypted PostgreSQL target.
- Move the Pi 5 hand-off from the template endpoint to MQTT over TLS with ACLs.
- Add JWT/API authentication for the device and future cloud clients.
- Mirror the live timer state on the Waveshare SPI display.
- Add multi-user run comparison and cloud-backed personal bests.
