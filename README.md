<p align="center">
  <img src="static/icons/splitbox-banner.png" alt="SplitBox — hardware-backed speedrunning timer" width="100%">
</p>

# SplitBox: IoT Speedrunning & Session Timer

A hardware-backed, cloud-connected speedrunning timer built for the DkIT Software Development IoT module (2026-27). SplitBox combines a Raspberry Pi 5 deck with a USB arcade button encoder and an SPI display, a FastAPI web application hosted on AWS, a SQLite database, and a Mosquitto MQTT broker secured with TLS and per-user ACLs.

---

## 1. Current Implementation

The current build is a working end-to-end system:

- Register, sign in and keep a signed-cookie session.
- Add games and categories.
- Build ordered split routes with optional cumulative target times.
- Time runs in the browser with a LiveSplit-style timer, PB comparisons and run history.
- Send a category route to the Raspberry Pi 5 over MQTT.
- Run the route on the Pi using the arcade buttons and display.
- Publish completed runs back over MQTT and save them into the web history.
- Lock the shared prototype Pi to one website account.

### Run locally

The web app is managed with `uv`:

```bash
uv sync
uv run fastapi dev main.py
```

Open <http://127.0.0.1:8000>. On startup the app creates `splitbox.db`; a local `.secret_key` is generated for session signing if `SECRET_KEY` is not set. Both are ignored by git.

```bash
uv run python init_db.py   # optional direct table creation
```

### Main flow

1. Create an account on `/register`.
2. Add a game from the dashboard.
3. Open the game and create a category.
4. Add the ordered splits on the category page.
5. Click **Send to Pi 5**, then run the route on the deck.
6. Finished runs appear in the category's run history and update the PB.

### Timer shortcuts

| Key | Action |
| :-- | :-- |
| `Space` | Start the attempt / record the next split |
| `Backspace` | Undo the last split |
| `R` | Reset the current attempt |

### Project layout

```text
main.py              # FastAPI routes for pages, forms and JSON endpoints
auth.py              # Session-backed current-user dependencies
security.py          # Argon2id password hashing and local secret handling
database.py          # SQLite engine, session factory and Base
models.py            # User / Game / Category / Split / Run / RunSplit
schemas.py           # Run-save and Pi 5 payload schemas
formatters.py        # Clock, delta, date and target-time parsing
mqtt_service.py      # Backend MQTT publisher/subscriber
run_service.py       # Shared run persistence and MQTT event handler
pi_access.py         # Single-owner guard for the shared prototype Pi
init_db.py           # Create tables directly from the models
database/schema.sql  # Generated SQLite schema reference
templates/           # Jinja pages (landing, auth, library, game, category, timer)
static/              # SplitBox CSS, browser timer JS and icons
Dockerfile           # FastAPI web image
compose.yaml         # Web + Mosquitto Docker stack
deploy/mosquitto/    # Mosquitto config, ACLs, ignored credentials/certs
hardware/            # Raspberry Pi 5 application and hardware tests
  splitbox_pi.py     # production Pi entry point
  mqtt_client.py     # Pi MQTT bridge
  mqtt_test.py       # standalone MQTT verification
  display_test.py    # SPI display test
  button_test.py     # USB encoder test
  timer_test.py      # independent local timer test
```

---

## 2. Raspberry Pi 5 Hardware Setup

The `hardware/` folder contains the production application and independent tests:

| File | Purpose |
| :--- | :--- |
| `splitbox_pi.py` | Production Pi application: display, buttons, timer and MQTT |
| `display_test.py` | SPI LCD display smoke test |
| `button_test.py` | USB encoder K1/K2 detection test |
| `timer_test.py` | Local display + button timer test |
| `mqtt_test.py` | Standalone MQTT route/event test |

The tests are independent of the production application.

### Pi prerequisites

```bash
sudo apt update
sudo apt install -y swig build-essential python3-dev liblgpio-dev evtest mosquitto-clients
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Enable SPI and join the relevant groups:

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

### Display wiring — Waveshare 2.4" ILI9341 module

Hardware: **Waveshare 2.4-inch LCD TFT Display Module**, 240x320, ILI9341 controller, SPI interface.

<p align="center">
  <img src="hardware/fritzing.png" alt="Fritzing wiring diagram showing the Raspberry Pi 5, Waveshare 2.4-inch LCD and SJ@JX USB encoder" width="100%">
</p>

*Fritzing wiring diagram: Raspberry Pi 5, Waveshare 2.4-inch ILI9341 display and SJ@JX zero-delay USB encoder with K1/K2 buttons.*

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

The display smoke test is portrait (`320x240` panel with `rotate=1`, logical `240x320`). It runs green from `0.0` to `5.0`, gold from `5.0` to `10.0`, then flashes `10.0` / `DONE`.

### Button mapping — SJ@JX zero-delay encoder

Hardware: **SJ@JX DIY Arcade Game Button & Joystick Kit** with its zero-delay USB encoder board. Linux enumerates the controller as **SHANWAN Generic USB Joystick**.

| Hardware input | Encoder port | Linux event code | Software role |
| :--- | :--- | :--- | :--- |
| Arcade Button 1 | K1 | `BTN_TRIGGER` (288) | Start / split |
| Arcade Button 2 | K2 | `BTN_THUMB` (289) | Reset hold |

Verified against the supplied SJ@JX encoder, which reports itself as a SHANWAN Generic USB Joystick.

```bash
uv run python button_test.py
```

If the codes differ, identify them with `sudo evtest` and update `BUTTONS` in `button_test.py`.

### Local hardware timer

`timer_test.py` combines the display and buttons without touching MQTT:

```bash
uv run python timer_test.py
```

- K1 starts the timer and records up to five splits.
- K1 presses within 200 ms of an accepted press are ignored to prevent bounce.
- Hold K2 for 2.5 seconds to reset.
- The fifth split ends the run; a new best is shown gold, otherwise the result flashes green before resetting.

This test uses landscape `320x240` (`rotate=0`) and the SplitBox beige/rainbow Mac-style window.

### Standalone MQTT test

On the Pi:

```bash
export MQTT_HOST=mqtt.splitboxtimer.fit
export MQTT_PORT=8883
export MQTT_USERNAME=splitbox-pi5
export MQTT_PASSWORD='your-pi-password!'
export MQTT_CA_CERT=/etc/ssl/certs/ca-certificates.crt
export MQTT_DEVICE_ID=pi5

cd ~/SplitBox/hardware
uv run python mqtt_test.py
```

Click **Send to Pi 5** in the web app. The test prints the loaded category and split list. Use `--publish-test` to test the Pi-to-server event path.

### Production Pi application

`splitbox_pi.py` is the real Pi entry point. It loads category routes, runs the timer against those splits, publishes `run_finished`, and queues runs while MQTT is offline.

Create `/etc/splitbox-pi.env`:

```bash
MQTT_HOST=mqtt.splitboxtimer.fit
MQTT_PORT=8883
MQTT_USERNAME=splitbox-pi5
MQTT_PASSWORD=your-pi-password!
MQTT_CA_CERT=/etc/ssl/certs/ca-certificates.crt
MQTT_DEVICE_ID=pi5
```

Install the service:

```ini
[Unit]
Description=SplitBox Pi timer
After=network-online.target
Wants=network-online.target

[Service]
User=YOUR_USER
WorkingDirectory=/home/YOUR_USER/SplitBox/hardware
EnvironmentFile=/etc/splitbox-pi.env
ExecStart=/home/YOUR_USER/SplitBox/hardware/.venv/bin/python splitbox_pi.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now splitbox-pi
```

After a pull, update dependencies and restart:

```bash
cd ~/SplitBox/hardware && uv sync
sudo systemctl restart splitbox-pi
```

### Hardware troubleshooting

- `lgpio` build errors: install `swig build-essential python3-dev liblgpio-dev`, remove `hardware/.venv`, then `uv sync`.
- `SPI device not found`: enable SPI with `raspi-config`, confirm `/dev/spidev0.0`, and reboot.
- Blank display: check 3.3V, ground and MOSI/SCLK/CE0/DC25/RST27 wiring.
- Wrong colours: add `bgr=True` to the `ili9341(...)` call.
- Wrong orientation: change `PANEL_ROTATE` in the relevant test/app.
- MQTT TLS: use `/etc/ssl/certs/ca-certificates.crt` as the CA bundle.

---

## 3. System Architecture

### Deployed architecture

```mermaid
flowchart LR
    Browser["Browser"] -->|HTTPS 443| Nginx["Nginx on EC2<br/>Let's Encrypt TLS"]
    Nginx -->|HTTP 127.0.0.1:8000| Web["Docker: FastAPI web app"]
    Web -->|SQLAlchemy| DB[("SQLite volume<br/>/data/splitbox.db")]
    Web <-->|MQTT over TLS 8883| Broker["Docker: Mosquitto broker"]
    Pi["Raspberry Pi 5"] <-->|MQTT over TLS 8883<br/>mqtt.splitboxtimer.fit| Broker
    Pi --> Display["Waveshare ILI9341<br/>SPI display"]
    Pi --> Buttons["SJ@JX USB encoder<br/>K1 / K2"]
```

The web container and Mosquitto container share the Compose network. The web app reaches the broker through the `mqtt.splitboxtimer.fit` network alias, so the broker certificate hostname remains valid. The Pi reaches the broker through the public DNS name, Elastic IP and security group restricted to the Pi's current public IP.

### Components

| Component | Responsibility |
| :--- | :--- |
| Nginx | Public HTTPS endpoint, TLS termination, reverse proxy to FastAPI |
| FastAPI web app | Jinja pages, form routes, session auth, REST endpoints and MQTT client |
| SQLite | Users, games, categories, splits, runs and per-run split snapshots |
| Mosquitto | Publish/subscribe transport between the web app and Pi |
| Raspberry Pi 5 | Physical button input, timer state, SPI display and MQTT bridge |
| Docker Compose | Runs the web app and broker as containers on the EC2 host |

### Main data flow

1. The browser sends a category ID to `POST /api/categories/{id}/send-to-pi`.
2. FastAPI verifies the category owner and the configured `PI_OWNER_USERNAME`.
3. FastAPI publishes a retained JSON route to `splitbox/device/pi5/load`.
4. The Pi receives the route, displays the category/split count and freezes that route when K1 starts a run.
5. On the final split, the Pi publishes a `run_finished` payload to `splitbox/device/pi5/event`.
6. The backend validates the payload, checks that the category belongs to the Pi owner, inserts `Run` and `RunSplit` rows, and updates PB calculations.
7. The next category page request shows the new run in history.

### Database schema

```text
users 1─* games 1─* categories 1─* splits
                        1─* runs 1─* run_splits
```

| Table | Purpose |
| :--- | :--- |
| `users` | Account identity, email and Argon2id password hash |
| `games` | A user's game library |
| `categories` | Routes belonging to a game |
| `splits` | Ordered checkpoints, optional targets and position |
| `runs` | Completed attempts, timestamps and total time |
| `run_splits` | Per-split snapshot of segment and cumulative times |

### MQTT topics and ACLs

| Topic | Direction | Purpose |
| :--- | :--- | :--- |
| `splitbox/device/pi5/load` | Server → Pi | Retained category and split route |
| `splitbox/device/pi5/event` | Pi → server | `run_finished` and diagnostic events |

Mosquitto configuration:

- TLS listener only on `8883`.
- `allow_anonymous false`.
- `splitbox-server` can write loads and read events.
- `splitbox-pi5` can only read its own load topic and write its own event topic.
- Port `1883` is never published.

### Reflection and limitations

This project is an extensive prototype rather than a production deployment. The choices below were deliberate for a single-Pi, single-instance demonstration; the right-hand column records what would need to change for a broader service.

| Area | Prototype choice | Reflection / limitation |
| :--- | :--- | :--- |
| Database | SQLite volume on EBS | Simple and low-maintenance, but single-writer and unsuitable for multiple web workers or high availability. PostgreSQL would be the first scaling step. |
| Web auth | Signed session cookies | Appropriate for the same-origin server-rendered app; no JWT/API token or CSRF tokens yet. Public deployment would need CSRF and rate limiting. |
| Device ownership | `PI_OWNER_USERNAME` locks the single shared Pi to one account | Prevents other users from controlling the Pi, but users cannot register their own devices. A `Device` table and pairing flow would be the next security step. |
| MQTT devices | One shared Pi user (`splitbox-pi5`) with topic ACLs | TLS and ACLs restrict access, but the credentials are shared for the demo. A real deployment needs per-device credentials and pairing. |
| Horizontal scaling | Single web container and SQLite | No horizontal scaling or high availability. PostgreSQL/RDS and multiple workers would be required. |
| Certificate renewal | MQTT certificates copied into the broker directory | Renewal works, but copying is manual. A renewal deploy hook would remove that operational risk. |
| CSRF/rate limits | Not implemented | Acceptable for this local prototype, but not for a public multi-user service. |
| Offline runs | Queued in memory on the Pi | Keeps the timer usable when MQTT drops, but a restart before reconnect loses the queue. Persisting it to disk would fix that. |

---

## 4. Bill of Materials (Zero-Solder Hardware Setup)

| Component | Specification | Interface & Wiring Method |
| :--- | :--- | :--- |
| **Single Board Controller** | Raspberry Pi 5 | Core hardware node running Python HID reader, SPI screen driver and MQTT client. |
| **Display Module** | Waveshare 2.4" LCD TFT (240x320, ILI9341, SPI) | Female-to-female DuPont cables to the Pi GPIO SPI header. |
| **Control Interface** | **SJ@JX DIY Arcade Game Button & Joystick Kit** with zero-delay USB encoder (enumerates as **SHANWAN Generic USB Joystick**) | Buttons connect to the encoder via 2-pin harnesses; encoder plugs into USB. |
| **Action Buttons (x2)** | 28mm arcade push buttons | K1 = start/split, K2 = reset hold. |
| **Hardware Resistors** | None required | Debouncing handled by the encoder; software also debounces K1. |

---

## 5. Prototype Hardware Pin & Interface Mapping

### Display — Waveshare 2.4" ILI9341

The full visual wiring layout is in [`hardware/fritzing.png`](hardware/fritzing.png).

| Screen pin | Pi 5 pin | Physical pin # | Function |
| :--- | :--- | :--- | :--- |
| VCC | 3.3V | 1 | Power |
| GND | Ground | 6 | Ground |
| DIN | SPI0_MOSI | 19 | Data out |
| CLK | SPI0_SCLK | 23 | Clock |
| CS | SPI0_CE0 | 24 | Chip select |
| DC | GPIO25 | 22 | Data/command |
| RST | GPIO27 | 13 | Display reset |
| BL | 3.3V | 17 | Backlight |

### USB encoder — SJ@JX / SHANWAN

| Hardware input | Encoder port | Linux input | Software role |
| :--- | :--- | :--- | :--- |
| Arcade Button 1 | K1 | `BTN_TRIGGER` | Start / split |
| Arcade Button 2 | K2 | `BTN_THUMB` | Reset hold |
| USB out | USB-A | `/dev/input/event*` | USB HID gamepad |

---

## 6. Security Architecture

### Data in transit

- Public web traffic is HTTPS via Nginx and Let's Encrypt.
- `COOKIE_SECURE=1` ensures the session cookie is HTTPS-only.
- MQTT uses TLS on `8883`; port `1883` is not exposed.
- The Pi validates the broker certificate against the system CA bundle.
- Security groups expose only `22`, `80`, `443` and the restricted MQTT `8883` port.

### Data at rest

- SQLite lives in a Docker-mounted `data/` directory on encrypted EBS.
- The container runs as non-root UID `10001`.
- Passwords use Argon2id hashes.
- SQLAlchemy parameterizes database queries.
- `.env`, `.secret_key`, MQTT passwords and broker certificates are gitignored.

### Access control

- Pages use signed sessions; API routes require an authenticated session.
- Only the configured `PI_OWNER_USERNAME` can publish a route to the shared Pi.
- MQTT run events are rejected unless the category belongs to the Pi owner.
- Mosquitto disables anonymous access and uses separate server and Pi users with ACLs.
- The browser never receives the MQTT credentials.

### Known limitations

- One shared Pi is locked to one account; users cannot register their own devices yet.
- The Pi uses shared MQTT credentials rather than per-device credentials.
- Forms do not yet use CSRF tokens.
- SQLite is suitable for the prototype, not multiple web workers.
- MQTT certificates are copied manually; renewal propagation is not automated.
- Offline runs are queued in memory on the Pi and are lost if the process restarts before reconnecting.

---

## 7. Docker Deployment

The live deployment uses Docker for the web app and broker, while Nginx remains on the EC2 host for the existing domain and certificates.

### Environment

Create `/opt/splitbox/.env` (never commit it):

```text
SECRET_KEY=replace-with-a-random-secret
MQTT_PASSWORD=your-server-mqtt-password
PI_OWNER_USERNAME=your-website-username
```

```bash
chmod 600 .env
```

### Data directory

The web container runs as UID `10001`:

```bash
mkdir -p data
sudo chown -R 10001:10001 data
```

### Start

```bash
docker compose build web
docker compose up -d
docker compose ps
docker compose logs --tail=100 web
```

Check that the web log reports MQTT connectivity and that the broker is running.

### Nginx

Nginx proxies HTTPS traffic to the container:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    include proxy_params;
}
```

TLS is issued with:

```bash
sudo certbot --nginx -d splitboxtimer.fit -d www.splitboxtimer.fit
```

MQTT uses a separate certificate for `mqtt.splitboxtimer.fit`, copied into `deploy/mosquitto/certs/` with UID `1883` ownership and `600` permissions on the private key.

### Migrating from the systemd prototype

```bash
sudo systemctl stop splitbox
sudo systemctl disable splitbox

cd /opt/splitbox
cp splitbox.db "splitbox.db.pre-docker-$(date +%F-%H%M)"
mkdir -p data
sudo cp splitbox.db data/splitbox.db
sudo chown -R 10001:10001 data
docker compose up -d
```

Rollback:

```bash
docker compose down
sudo systemctl enable --now splitbox
```

---

## 8. Roadmap

- Add a `Device` table so each user can register and own their own Pi.
- Provision per-device MQTT usernames, passwords and ACLs instead of sharing `splitbox-pi5`.
- Add device pairing codes and a device management page.
- Move from SQLite to managed PostgreSQL for concurrency, backups and multi-worker deployment.
- Add CSRF tokens and rate limiting to the public forms.
- Automate MQTT certificate renewal/copying after Let's Encrypt renewal.
- Persist the Pi's offline run queue to disk.
- Add CI checks, tests and a deploy workflow.
