# AI Usage Declaration

I acknowledge the use of **DeepSeek V4.1 Flash 1017** to support the development and maintenance of **SplitBox**, a hardware-backed speedrunning timer built for the DkIT Software Development IoT module. The support covered the FastAPI web application, authentication, database models, the browser timer, the Raspberry Pi display and button tests, the production Pi application, MQTT publishing and subscription, Docker packaging, deployment and the architecture documentation.

The prompts used during development included:

**10 November 2026 - Web application and database**

- "Teach me how to turn this FastAPI sensor-reading template into a speedrunning timer app with users, games, categories and splits."
- "Show me how to model a user-owned game library with SQLAlchemy relationships and cascade deletes."
- "How do I add registration and login using signed-cookie sessions without introducing a frontend framework?"
- "How should I structure a FastAPI page route that checks the session user and renders a Jinja template?"

**10-13 November 2026 - Frontend and deployment**

- "Show me a clean SplitBox landing page and a shared layout with a session-aware header."
- "Teach me how to structure a reusable CSS design system and a browser timer using `requestAnimationFrame`."
- "How do I export a database schema and deploy this app to an Ubuntu EC2 instance with `uv`, systemd and Nginx?"
- "How do I create a matching favicon and social banner set from an SVG logo?"

**5-7 December 2026 - Hardware, MQTT and Docker**

- "Teach me how to drive an ILI9341 SPI display from a Raspberry Pi 5 with `luma.lcd`, including rotation and the correct wiring."
- "How do I read the SJ@JX USB encoder as an evdev gamepad, distinguish K1 and K2, and debounce a button press?"
- "Show me how to combine the display and buttons into a local timer with five splits, best-run feedback and a 2.5-second reset hold."
- "How should Mosquitto be configured for TLS on 8883, password authentication and topic ACLs?"
- "Show me how to publish a retained category route from FastAPI with `paho-mqtt` and subscribe to Pi run events."
- "How do I connect the web container to the Mosquitto container while keeping the certificate hostname valid?"
- "How do I keep one shared Pi locked to a single website account without building a full device-registration system?"
- "Why use Argon2id instead of PBKDF2, and how do I migrate an existing account cleanly?"
- "How should I document the architecture, security model, Docker deployment and known limitations for the submission?"

**Scope note:** This log covers the work represented by the committed history of the `SplitBox` repository. It is a set of reconstructed teaching summaries based on that work, not verbatim transcripts.

For each feature I used a consistent tutor prompt: explain the concept, show the smallest useful starting code, list the errors to expect, and give me one way to verify it.

---

# AI Chat Log - DeepSeek V4.1 Flash 1017 / SplitBox

## 1. Repository foundation and importing the class template

**Date:** 15 October - 10 November 2026  
**Commits:** `8a859a3`, `c37e534`, `4318932`, `36701fb`

**Purpose:** Start from the original project README, then import the FastAPI class exercise as the code template before transforming it into SplitBox.

### Input

Teach me how to structure a FastAPI project for this IoT timer. I have an old class example with SQLAlchemy, Jinja templates, a sensor database and static assets. How should I bring it in without keeping the sensor-specific application?

### Response

Keep a clean application entry point, a database module, an ORM model module and a `templates`/`static` directory. The old class code is useful as a template for FastAPI routing and SQLAlchemy setup, but the sensor-specific templates and `readings.db` should become reference material, not part of the new product. Do the import as one explicit baseline commit so the later changes are easy to review.

### Starting point

```text
main.py
database.py
models.py
schemas.py
templates/
static/
pyproject.toml
```

### Implementation

I created the repository history, expanded the README into a project brief, and imported the class files as the starting point. Commits: `8a859a3`, `c37e534`, `4318932`, `36701fb`.

---

## 2. FastAPI shell and SplitBox landing page

**Date:** 10 November 2026  
**Commit:** `f2be7d8`

**Purpose:** Replace the class templates with a SplitBox shell and a public landing page.

### Input

Show me how to strip the old FastAPI sensor application down to a small app with a shared layout, static CSS, a landing page and a settings-aware lifespan. I want to keep using Jinja templates and `uv`.

### Response

Use a `lifespan` context manager for startup and shutdown, mount `/static`, configure `Jinja2Templates`, and keep the shell in a single `layout.html` with blocks for content and page-specific scripts. The landing page should explain the product before asking for an account. Put the visual language in reusable CSS variables rather than inline styles.

### Starting code

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="SplitBox", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
```

```jinja
{% extends "layout.html" %}
{% block content %}
<section class="hero">
  <h1>Split your runs. <em>Beat your best.</em></h1>
</section>
{% endblock %}
```

### Implementation

I replaced the class UI with a SplitBox layout, landing page, shared styles and `uv` dependency setup. Commit: `f2be7d8`.

---

## 3. SQLAlchemy data model and SQLite database

**Date:** 10 November 2026  
**Commit:** `12b00d3`

**Purpose:** Model the SplitBox entities and make the database reproducible.

### Input

Teach me how to model users, games, categories, splits and runs with SQLAlchemy. I need ownership, ordering for splits, submitted run times and a way to store the per-split timing snapshot.

### Response

Use a clear ownership chain: `User → Game → Category → Split`, with `Category → Run → RunSplit`. Cascade deletes at the game/category level so deleting a game does not leave orphan data. Keep `RunSplit` as a snapshot with its own name, segment time and cumulative time, because later edits to the route must not rewrite history. Add a `position` column for split order and a target time in milliseconds.

### Starting code

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    games: Mapped[list[Game]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

class Category(Base):
    __tablename__ = "categories"
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    splits: Mapped[list[Split]] = relationship(
        back_populates="category",
        cascade="all, delete-orphan",
        order_by="Split.position",
    )
```

### Implementation

I added the SQLAlchemy models, engine/session factory, `init_db.py` and a generated `database/schema.sql` reference. Commit: `12b00d3`.

---

## 4. Accounts, sessions and the first password hashing

**Date:** 10 November 2026  
**Commit:** `bfef9e6`

**Purpose:** Add registration, login, logout and route protection.

### Input

Show me how to implement account registration and login in FastAPI without JavaScript. How do I keep the user signed in and protect pages and API routes?

### Response

Hash the password with a random salt and a deliberately slow algorithm. Store only the hash. On login, verify it, then store the user ID in a signed session cookie through Starlette's `SessionMiddleware`. Add reusable dependencies for optional current user, page-required user and API-required user. Page routes redirect to `/login`; API routes return a JSON 401 instead.

### Starting code

```python
app.add_middleware(
    SessionMiddleware,
    secret_key=get_secret_key(),
    same_site="lax",
    https_only=os.environ.get("COOKIE_SECURE", "0") == "1",
)

def require_page_user(user: CurrentUser) -> models.User:
    if user is None:
        raise AuthRequired()
    return user
```

### Implementation

I added registration/login templates, session handling, route dependencies and the initial password hashing helper. This commit used PBKDF2; it was intentionally replaced later in commit `05ba7a5` when Argon2id was required. Commit: `bfef9e6`.

---

## 5. Game library

**Date:** 10 November 2026  
**Commit:** `51a549f`

**Purpose:** Let a signed-in user create, edit and delete games.

### Input

How should I build a game library dashboard where the whole game card opens the game, and how do I ensure one user cannot access another user's game by changing the URL?

### Response

Load games with `Game.user_id == current_user.id`, not by trusting a route ID. Add an ownership helper that returns a 404 when the game is missing or belongs to someone else. Use POST forms with redirects so the browser flow stays simple. Return to the game page after creation so category creation is the obvious next action.

### Starting code

```python
def owned_game(db, user, game_id: int) -> models.Game:
    game = db.get(models.Game, game_id)
    if game is None or game.user_id != user.id:
        raise HTTPException(status_code=404, detail="Game not found")
    return game
```

### Implementation

I added the dashboard cards, add/edit/delete game forms and the game detail page. Commit: `51a549f`.

---

## 6. Categories

**Date:** 10 November 2026  
**Commit:** `4f243db`

**Purpose:** Organise each game into speedrun categories.

### Input

Show me how to add categories inside a game page and redirect the user straight into the new category so they can build its route.

### Response

Categories belong to a game, and the game belongs to the user. Check ownership on every category action. After creation, redirect to `/categories/{id}` rather than leaving the user on a page where they have to find the new category.

### Starting code

```python
category = models.Category(game_id=game.id, name=name)
db.add(category)
db.commit()
db.refresh(category)
return RedirectResponse(f"/categories/{category.id}", status_code=303)
```

### Implementation

I added the category list, category form, category route and rename/delete actions. Commit: `4f243db`.

---

## 7. Split route editor

**Date:** 10 November 2026  
**Commit:** `c365f30`

**Purpose:** Let the user build an ordered route with optional target splits.

### Input

How do I model an ordered list of splits, allow moving rows up and down, and accept times such as `01:42.018` without making the form fragile?

### Response

Store an explicit `position` integer and always render by position. For reordering, swap positions with the adjacent row rather than rewriting every position. Parse target times into milliseconds and keep the display formatting separate from storage. Re-index after deletion.

### Starting code

```python
def parse_time_input(value: str) -> int | None:
    parts = value.strip().replace(",", ".").split(":")
    seconds = float(parts.pop())
    total = seconds
    multiplier = 60
    for part in reversed(parts):
        total += float(part) * multiplier
        multiplier *= 60
    return int(round(total * 1000))
```

### Implementation

I added split creation, editing, deletion, ordering and target-time parsing. Commit: `c365f30`.

---

## 8. LiveSplit-style browser timer and run saving

**Date:** 10 November 2026  
**Commit:** `6c1a8aa`

**Purpose:** Time an attempt against the route and persist completed runs.

### Input

How do I build a timer that starts, records splits, supports undo/reset and compares live pace to a PB without drifting? How should the completed run reach FastAPI?

### Response

Use `performance.now()` for monotonic timing and `requestAnimationFrame` for display, so the timer is based on elapsed time rather than the number of frames. Keep the state machine explicit: idle, running and finished. Build the comparison map on the server from the personal best or targets. On finish, POST a JSON payload containing wall-clock timestamps, total milliseconds and the per-split snapshot.

### Starting code

```javascript
function tick() {
  if (phase !== "running") return;
  const elapsed = performance.now() - startedAt;
  clock.textContent = formatClock(elapsed);
  requestAnimationFrame(tick);
}
```

```json
{
  "category_id": 1,
  "total_ms": 60000,
  "splits": [
    {"split_id": 1, "name": "City", "segment_ms": 30000, "cumulative_ms": 30000}
  ]
}
```

### Implementation

I added the timer page, timer JavaScript, JSON run endpoint, comparison data and PB summaries. Commit: `6c1a8aa`.

---

## 9. Run history and PB badges

**Date:** 10 November 2026  
**Commit:** `deaa46e`

**Purpose:** Show completed attempts and identify the personal best.

### Input

How do I show a category's run history, mark the PB, compare other runs to it, and delete a run safely?

### Response

Sort runs by `started_at` descending. Compute the PB as the minimum total time. Mark the best run's ID rather than comparing displayed times, because equal times are possible. Delete through a POST form and redirect back to the category.

### Implementation

I added the history section, PB badge, delta display and run deletion. Commit: `deaa46e`.

---

## 10. Pi hand-off endpoint

**Date:** 10 November 2026  
**Commit:** `454f340`

**Purpose:** Create the first web-to-Pi control path.

### Input

How should the web app send a category route to the Raspberry Pi before the full MQTT client exists?

### Response

Build the category payload on the server and expose a small JSON endpoint. At this stage it can return/log the payload so the UI flow is testable; later the same payload becomes the MQTT retained load message. Keep the endpoint authenticated and scoped to the category owner.

### Starting code

```python
payload = schemas.Pi5Payload(
    category_id=category.id,
    category_name=category.name,
    game_name=category.game.name,
    splits=[...],
)
```

### Implementation

I added the send-to-Pi endpoint, payload schema, button and JavaScript request. Commit: `454f340`.

---

## 11. UI polish, accessibility and removing the sensor template

**Date:** 10-11 November 2026  
**Commits:** `6b16cde`, `cfbe0d0`

**Purpose:** Make the app feel like a product rather than a set of class pages.

### Input

Show me how to improve navigation, empty states and form feedback while keeping the Jinja templates accessible. I also want to remove the unused sensor templates and database.

### Response

Use semantic landmarks, labels tied to inputs, a skip link, visible focus states and clear empty-state calls to action. Remove dead class-template assets instead of leaving two competing applications in the repository. Keep page-specific JavaScript in a block so the timer can load only where needed.

### Implementation

I removed the old sensor templates and database, added navigation/empty-state fixes, and later reworked the templates and responsive CSS. Commits: `6b16cde`, `cfbe0d0`.

---

## 12. AWS deployment and database configuration

**Date:** 10-12 November 2026  
**Commits:** `d5c9627`, `e74d861`

**Purpose:** Move from a local development copy to a reproducible AWS deployment.

### Input

Teach me how to deploy this FastAPI app to an Ubuntu EC2 instance with `uv`, systemd, Nginx and HTTPS, and make the database path configurable.

### Response

Keep the app behind Nginx on `127.0.0.1:8000`, let Nginx terminate TLS with Let's Encrypt, and run Uvicorn under systemd. Use an environment file for the session secret and database URL. Do not run `fastapi dev` in production. Bind the database to the configured path and enable secure cookies once HTTPS is active.

### Implementation

I added the deployment notes, `DATABASE_URL` environment support and production cookie setting. Commits: `d5c9627`, `e74d861`.

---

## 13. SplitBox icon and social banner

**Date:** 13 November 2026  
**Commit:** `a757aab`

**Purpose:** Make the browser tab and shared links match the in-app SplitBox logo.

### Input

How do I create a favicon, Apple touch icon, manifest icons and a 1200x630 social banner that match an SVG logo, and wire the Open Graph metadata?

### Response

Use a simple, high-contrast mark at small sizes. Export several PNG sizes and an ICO fallback, keep an SVG version for modern browsers, and use a separate wide banner for link previews. Reference the absolute production URL in the Open Graph tags.

### Implementation

I generated the icon set and banner, updated the manifest and layout metadata, and removed the old generic icons. Commit: `a757aab`.

---

## 14. Raspberry Pi display test

**Date:** 5 December 2026  
**Commit:** `1dc51fe`

**Purpose:** Prove the Waveshare 2.4" ILI9341 SPI display and its wiring before combining it with the buttons.

### Input

Teach me how to initialise the display on a Pi 5 with `luma.lcd`, including the rotation needed for a 240x320 panel and a simple timed screen. What errors will I hit with SPI, `lgpio` and certificates?

### Response

Enable SPI, verify `/dev/spidev0.0`, and expect the panel's native mode to be 320x240. Use `rotate=1` to draw a logical 240x320 portrait image. The display test draws a large timer, changes from green to gold, stops at ten seconds and flashes `DONE`. The setup needs `swig`, `build-essential`, `python3-dev` and `liblgpio-dev` on the Pi.

### Starting code

```python
serial = spi(
    port=0,
    device=0,
    bus_speed_hz=32_000_000,
    gpio_DC=25,
    gpio_RST=27,
)
device = ili9341(serial, width=320, height=240, rotate=1)
```

### Implementation

I added `display_test.py` and the Pi setup documentation, including the SPI/`lgpio` troubleshooting. Commit: `1dc51fe`.

---

## 15. USB encoder button test

**Date:** 5 December 2026  
**Commit:** `caf0c7a`

**Purpose:** Detect K1 and K2 independently before wiring them into a timer.

### Input

How do I read the SJ@JX zero-delay USB encoder on Linux? How do I find the event device, distinguish the two buttons and verify the mapping with `evtest`?

### Response

Use `evdev`, find a device exposing the relevant `EV_KEY` codes, and read key events in a loop. Do not assume the README's `BTN_THUMB`/`BTN_THUMB2` mapping; run `evtest`. The actual encoder reports K1 as `BTN_TRIGGER` and K2 as `BTN_THUMB`. Add the user to the `input` group.

### Starting code

```python
from evdev import InputDevice, ecodes, list_devices

BUTTONS = {
    ecodes.BTN_TRIGGER: "K1",
    ecodes.BTN_THUMB: "K2",
}
```

### Implementation

I added the standalone button test, installed `evdev`, and corrected the mapping after inspecting the real encoder. Commit: `caf0c7a`.

---

## 16. Local hardware timer

**Date:** 6 December 2026  
**Commit:** `a5ea633`

**Purpose:** Combine the display and buttons into a local timer independent of the web app.

### Input

How do I combine the display loop and `evdev` loop on one Pi without one blocking the other, and draw a SplitBox-style Mac window on the LCD?

### Response

Use a selector with a short timeout and draw at a fixed frame interval. Keep the timer state in the main loop and let the MQTT network loop run only when introduced later. Draw the beige desktop, rainbow strip and pinstriped title bar directly with Pillow. Use a 200 ms debounce for K1 and a 2.5-second hold for K2.

### Implementation

I added `timer_test.py`, then consolidated the hardware setup documentation into the main README. Commit: `a5ea633`.

---

## 17. Five-split finish, best feedback and K1 debounce

**Date:** 6 December 2026  
**Commits:** `2da06b1`, `947d388`

**Purpose:** Make the hardware timer behave like a short race and ignore accidental button bounce.

### Input

How do I finish after exactly five splits, display a new best in gold, flash a non-best result in green, then reset automatically? Also, how do I stop a held or bouncing K1 from starting a run and immediately adding a split?

### Response

Track a fixed total split count and a per-script best time. On the fifth split, enter a finished phase: gold for a new best, otherwise flash green for three seconds, then reset to a fresh timer. Record an accepted K1 timestamp and ignore another K1 event within 200 ms; reset that debounce state on reset and auto-reset.

### Starting code

```python
if name == "K1" and event.value == 1:
    if last_k1_at is not None and now - last_k1_at < 0.2:
        continue
    last_k1_at = now
```

### Implementation

I added the five-split finish, best/result flashing, auto-reset and K1 lockout. Commits: `2da06b1`, `947d388`.

---

## 18. Docker build and Compose stack

**Date:** 6 December 2026  
**Commits:** `9d9cbb9`, `8f84d68`

**Purpose:** Package the web application so it can run consistently on EC2.

### Input

Teach me how to containerise the FastAPI app with `uv`, a non-root user, a persistent SQLite directory and Docker Compose. How do I keep the database and secrets out of the image?

### Response

Use a Python 3.13 slim image, install `uv`, copy the dependency manifests first, run `uv sync --frozen --no-dev`, then copy the source. Add a non-root UID, create `/data`, and bind-mount `./data` for SQLite. Use `.env` at runtime, not build time. Publish the web port only on `127.0.0.1` so host Nginx remains the public entry point.

### Starting code

```dockerfile
FROM python:3.13-slim
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
RUN useradd --create-home --uid 10001 splitbox
USER splitbox
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Implementation

I added the Dockerfile, `.dockerignore`, Compose web service, `.env.example` and `data/` ignore rule. Commits: `9d9cbb9`, `8f84d68`.

---

## 19. Mosquitto broker and ACLs

**Date:** 6 December 2026  
**Commit:** `43a144f`

**Purpose:** Add the publish/subscribe service and secure the channels.

### Input

How should I configure Mosquitto for TLS on 8883, password authentication and per-user topic ACLs, and run it in the same Compose stack?

### Response

Disable anonymous access, require a password file and an ACL file, expose only 8883, and mount the TLS certificate, chain and private key read-only. The server user can publish loads and read events; the Pi user can only read its load topic and write its event topic. Never publish 1883.

### Starting code

```conf
listener 8883 0.0.0.0
allow_anonymous false
password_file /mosquitto/config/passwd
acl_file /mosquitto/config/aclfile
cafile /mosquitto/certs/chain.pem
certfile /mosquitto/certs/fullchain.pem
keyfile /mosquitto/certs/privkey.pem
```

### Implementation

I added the Mosquitto service, TLS config and ACL file. The credentials and certificates remain gitignored. Commit: `43a144f`.

---

## 20. Backend paho client and real send-to-Pi publishing

**Date:** 7 December 2026  
**Commits:** `654fedb`, `d19ca49`

**Purpose:** Replace the HTTP stub with a real MQTT publisher and event subscriber.

### Input

Show me how to keep a long-lived `paho-mqtt` client in FastAPI, publish a retained category load with QoS 1, and subscribe to device events without blocking the web process.

### Response

Create one `MqttService`, configure it from environment variables, call `connect_async` and `loop_start`, and keep the client in app state. Publish retained load messages and use a callback for incoming events. If MQTT is not configured, keep the web app usable but return 503 from the send endpoint rather than pretending the route was queued.

### Starting code

```python
client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id=f"splitbox-server-{device_id}",
    protocol=mqtt.MQTTv311,
)
client.username_pw_set(username, password)
client.tls_set(ca_certs=ca_certs, tls_version=ssl.PROTOCOL_TLS)
client.connect_async(host, port, keepalive=60)
client.loop_start()
```

### Implementation

I added the paho dependency, MQTT service, lifespan start/stop and the real send-to-Pi publish. Commits: `654fedb`, `d19ca49`.

---

## 21. Persisting completed runs from MQTT

**Date:** 7 December 2026  
**Commit:** `eecbc88`

**Purpose:** Make device events update the same database as the browser timer.

### Input

How do I share the run-saving logic between the HTTP `/api/runs` endpoint and the MQTT subscriber, and reject malformed or mismatched events without crashing the network thread?

### Response

Extract one `save_run_record` function that validates the split IDs, snapshots the split times, commits the run and refreshes the category. The HTTP route turns validation failures into 400 responses; the MQTT handler logs and ignores them. Use a fresh SQLAlchemy session in the callback thread.

### Starting code

```python
def save_run_record(db, category, payload):
    valid_ids = {split.id for split in category.splits}
    if any(item.split_id not in valid_ids for item in payload.splits):
        raise ValueError("The run does not match this category's split route.")
    ...
    db.commit()
    return run, previous_best
```

### Implementation

I added `run_service.py`, refactored `/api/runs`, and handled `run_finished` MQTT events. Commit: `eecbc88`.

---

## 22. Pi MQTT bridge and standalone test

**Date:** 7 December 2026  
**Commits:** `9124711`, `f09f07d`, `3be735a`

**Purpose:** Give the Pi a reusable MQTT bridge and test it independently of the timer.

### Input

How should the Pi subscribe to a retained category route, publish run events and queue a result if the connection drops? How can I test this without coupling it to the timer?

### Response

Keep `MqttBridge` separate from the timer. It stores the latest route, subscribes to the load topic, queues runs while disconnected, flushes on reconnect and reconnects automatically. Build a separate `mqtt_test.py` that prints connection state and loaded routes; this validates the broker path without importing the timer.

### Starting code

```python
load_topic = f"splitbox/device/{device_id}/load"
event_topic = f"splitbox/device/{device_id}/event"
client.subscribe(load_topic, qos=1)
```

### Implementation

I added `paho-mqtt` to the hardware project, the Pi bridge and the standalone MQTT test. Commits: `9124711`, `f09f07d`, `3be735a`.

---

## 23. Docker network alias for the broker

**Date:** 7 December 2026  
**Commit:** `a300e3e`

**Purpose:** Fix the web container timing out when connecting to Mosquitto via the host gateway.

### Input

The web container resolves the MQTT hostname to `172.17.0.1`, but connecting to `8883` times out. The Pi can connect externally. How should the two containers communicate without weakening the TLS hostname check?

### Response

Use a Docker network alias so the broker container answers to `mqtt.splitboxtimer.fit` on the Compose network. The web container resolves that name to the Mosquitto container directly, the certificate hostname still matches, and the host port remains available only for the Pi.

### Implementation

I removed the `extra_hosts` mapping and added the network alias to the Mosquitto service. Commit: `a300e3e`.

---

## 24. Production Pi application

**Date:** 7 December 2026  
**Commit:** `46a4173`

**Purpose:** Combine the display, buttons, timer, route loading and run publishing into one entry point.

### Input

How do I turn the successful hardware tests into a production Pi app without importing the test files? It needs to keep working locally if MQTT is unavailable and publish finished runs when connected.

### Response

Keep the tests separate and make `splitbox_pi.py` self-contained. Freeze the selected route when a run starts, use its split names and count, and use a five-split local fallback when no route has been loaded. Publish only when the run is associated with a real category and all split IDs are present. The bridge queues the result if MQTT is offline.

### Implementation

I added the production Pi application with route-aware timing, local fallback, publishing and shutdown handling. Commit: `46a4173`.

---

## 25. Locking the shared Pi to one owner

**Date:** 7 December 2026  
**Commit:** `256a169`

**Purpose:** Stop every website user from controlling the single prototype Pi.

### Input

Without building a full device-registration system, how do I restrict the shared Pi to one database user and make sure device events cannot write runs into another user's category?

### Response

Add a small owner policy module reading `PI_OWNER_USERNAME`. Check it in the send-to-Pi endpoint, hide the button for non-owners, and check the category's owner again in the MQTT event handler. This is a single-device guard, not a replacement for per-user device registration.

### Starting code

```python
def is_pi_owner(user: models.User | None) -> bool:
    owner = os.environ.get("PI_OWNER_USERNAME", "").strip().lower()
    return bool(owner) and user is not None and user.username.lower() == owner
```

### Implementation

I added `pi_access.py`, the endpoint check, template conditions, event ownership validation and Compose environment wiring. Commit: `256a169`.

---

## 26. Argon2id password hashing

**Date:** 7 December 2026  
**Commit:** `05ba7a5`

**Purpose:** Replace the original password hashing with Argon2id and remove the legacy fallback.

### Input

Why should the project use Argon2id instead of PBKDF2, and how do I switch without leaving old salt columns or legacy verification code in the project? What should happen to existing accounts?

### Response

Argon2id is memory-hard and is the modern default for password hashing. The encoded hash contains its own salt and parameters, so the separate salt column is unnecessary. For a fresh prototype database, remove the salt column and PBKDF2 fallback entirely, update the registration and verification paths, and rebuild the image because the dependency changes.

### Starting code

```python
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

HASHER = PasswordHasher()

def hash_password(password: str) -> str:
    return HASHER.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    try:
        return HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False
```

### Implementation

I added `argon2-cffi`, removed `password_salt` from the model and schema, removed the PBKDF2 verifier, updated the UI text, and pinned Python 3.13 for the `cffi` build. Commit: `05ba7a5`.

---

## 27. Architecture documentation and Fritzing diagram

**Date:** 7 December 2026  
**Commits:** `8559e01`, `47acec3`

**Purpose:** Make the repository's architecture, security, deployment and limitations match the implemented system.

### Input

How should I document the actual Docker/Nginx/FastAPI/SQLite/Mosquitto/Pi architecture for the submission, including the data flow, security controls and honest limitations? How do I link the Fritzing wiring diagram and the specific hardware models?

### Response

Use a diagram that matches the deployed system rather than the original target design. Document the HTTPS entry point, Docker network, SQLite store, MQTT topics and ACLs, the Pi's role and the single-owner limitation. Add a reflection table instead of pretending the prototype has a production stage. Embed the Fritzing sketch next to the display wiring and name the actual Waveshare display and SJ@JX/SHANWAN encoder.

### Implementation

I rewrote the README architecture and deployment sections, added the reflection/limitations table, embedded `hardware/fritzing.png`, and corrected the hardware names. Commits: `8559e01`, `47acec3`.

---

## Closing note

I used DeepSeek V4.1 Flash 1017 as a tutor for the concepts and starting code above. I reviewed the suggestions, adapted them to the SplitBox API, database, hardware and Docker deployment, tested the resulting paths on the Raspberry Pi and EC2, and made the implementation decisions myself. The committed implementation is the checked result, not unverified generated text.
