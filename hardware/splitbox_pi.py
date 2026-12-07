"""Production Pi entry point for SplitBox.

Run on the Raspberry Pi 5:
    cd hardware
    uv run python splitbox_pi.py

K1 starts and records splits. Hold K2 for 2.5 seconds to reset. A category
route can be loaded over MQTT; completed runs are published back to the
backend.
"""

from __future__ import annotations

import selectors
import time
from datetime import datetime, timezone
from pathlib import Path

import evdev
from PIL import Image, ImageDraw, ImageFont

from mqtt_client import MqttBridge

WIDTH = 320
HEIGHT = 240
PANEL_WIDTH = 320
PANEL_HEIGHT = 240
PANEL_ROTATE = 0

SPI_PORT = 0
SPI_DEVICE = 0
SPI_SPEED_HZ = 32_000_000
DC_PIN = 25
RST_PIN = 27

BLACK = (0, 0, 0)
PAPER = (247, 240, 225)
DESKTOP = (203, 191, 169)
DESKTOP_DOT = (193, 180, 156)
INK = (36, 29, 19)
DIM = (120, 107, 88)
GREEN = (46, 125, 50)
GOLD = (194, 138, 0)
WHITE = (255, 255, 255)
BLUE = (0, 107, 150)
RAINBOW = [
    (97, 187, 70),
    (253, 184, 39),
    (245, 130, 31),
    (224, 58, 62),
    (150, 61, 151),
    (0, 157, 220),
]

EV_KEY = 1
LOCAL_SPLITS = 5
RESET_HOLD_SECONDS = 2.5
K1_DEBOUNCE_SECONDS = 0.2
FINISH_DISPLAY_SECONDS = 3.0
FLASH_INTERVAL = 0.25
FRAME_INTERVAL = 0.1

K1_CODE = evdev.ecodes.BTN_TRIGGER
K2_CODE = evdev.ecodes.BTN_THUMB


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    return ImageFont.load_default()


TITLE_FONT = load_font(14)
LABEL_FONT = load_font(12)
TIME_FONT = load_font(40)
SPLIT_FONT = load_font(14)


def format_time(seconds: float | None) -> str:
    if seconds is None:
        return "--:--.---"
    total_ms = int(seconds * 1000)
    minutes, remainder = divmod(total_ms, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{minutes:02d}:{secs:02d}.{millis:03d}"


def route_label(route: dict | None) -> str:
    if not route:
        return "NO ROUTE - LOCAL TEST"
    game = route.get("game_name", "").strip()
    category = route.get("category_name", "").strip()
    return f"{game} / {category}".strip(" /") or "ROUTE LOADED"


def draw_desktop(draw: ImageDraw.ImageDraw) -> None:
    draw.rectangle((0, 0, WIDTH, HEIGHT), fill=DESKTOP)
    for y in range(0, HEIGHT, 8):
        for x in range(0, WIDTH, 8):
            if ((x // 8) + (y // 8)) % 2 == 0:
                draw.rectangle((x, y, x + 7, y + 7), fill=DESKTOP_DOT)


def draw_window(draw: ImageDraw.ImageDraw, title: str) -> None:
    draw.rectangle((12, 12, 316, 236), fill=BLACK)
    draw.rectangle((8, 8, 312, 232), fill=PAPER, outline=BLACK, width=2)

    for index, color in enumerate(RAINBOW):
        x0 = round(8 + index * 304 / 6)
        x1 = round(8 + (index + 1) * 304 / 6)
        draw.rectangle((x0, 8, x1, 11), fill=color)

    draw.rectangle((8, 11, 312, 35), fill=PAPER)
    for line_y in range(11, 35, 3):
        draw.rectangle((8, line_y, 312, line_y + 1), fill=BLACK)
    draw.rectangle((8, 35, 312, 36), fill=BLACK)
    draw.rectangle((17, 17, 27, 27), fill=PAPER, outline=BLACK, width=1)

    title_width = int(draw.textlength(title, font=TITLE_FONT)) + 14
    title_box = (
        (WIDTH - title_width) // 2,
        14,
        (WIDTH + title_width) // 2,
        30,
    )
    draw.rectangle(title_box, fill=PAPER, outline=BLACK, width=1)
    draw.text((WIDTH // 2, 22), title, font=TITLE_FONT, fill=INK, anchor="mm")


def draw_frame(
    draw: ImageDraw.ImageDraw,
    elapsed: float,
    running: bool,
    finished: bool,
    is_best: bool,
    flash_on: bool,
    split_count: int,
    total_splits: int,
    last_split: float | None,
    best_time: float | None,
    k2_held_for: float | None,
    reset_notice: bool,
    route_text: str,
) -> None:
    draw_desktop(draw)
    draw_window(draw, "SplitBox Timer")

    if reset_notice:
        status = "RESET"
        color = GOLD
    elif finished:
        status = "NEW BEST" if is_best else "FINISHED"
        color = GOLD if is_best else GREEN
    elif k2_held_for is not None:
        remaining = max(0.0, RESET_HOLD_SECONDS - k2_held_for)
        status = f"HOLD K2 {remaining:.1f}s"
        color = GOLD
    elif running:
        status = "RUNNING"
        color = GREEN
    else:
        status = "READY - PRESS K1"
        color = INK

    timer_text = (
        format_time(elapsed)
        if not (finished and not is_best and not flash_on)
        else ""
    )

    draw.text((WIDTH // 2, 49), status, font=LABEL_FONT, fill=color, anchor="mm")
    draw.text(
        (WIDTH // 2, 65),
        route_text[:38],
        font=LABEL_FONT,
        fill=BLUE if route_text != "NO ROUTE - LOCAL TEST" else DIM,
        anchor="mm",
    )
    draw.text((WIDTH // 2, 92), timer_text, font=TIME_FONT, fill=color, anchor="mm")
    draw.text(
        (22, 137),
        f"SPLITS  {min(split_count, total_splits):02d}/{total_splits:02d}",
        font=SPLIT_FONT,
        fill=INK,
        anchor="lm",
    )
    draw.text(
        (298, 137),
        f"LAST  {format_time(last_split)}",
        font=SPLIT_FONT,
        fill=DIM,
        anchor="rm",
    )
    draw.text(
        (WIDTH // 2, 157),
        f"BEST  {format_time(best_time)}",
        font=LABEL_FONT,
        fill=GOLD if finished and is_best else DIM,
        anchor="mm",
    )

    if finished:
        draw.text((WIDTH // 2, 207), "AUTO RESET", font=LABEL_FONT, fill=DIM, anchor="mm")
        return

    bar_x, bar_y = 22, 176
    bar_w, bar_h = WIDTH - 44, 10
    draw.rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), outline=DIM, width=2)
    if k2_held_for is not None:
        fill_w = int(bar_w * min(1.0, k2_held_for / RESET_HOLD_SECONDS))
        if fill_w > 4:
            draw.rectangle(
                (bar_x + 2, bar_y + 2, bar_x + fill_w - 2, bar_y + bar_h - 2),
                fill=GOLD,
            )
        hint = "HOLD K2 TO RESET"
        hint_color = GOLD
    else:
        hint = "HOLD K2 2.5s = RESET"
        hint_color = DIM

    draw.text((WIDTH // 2, 207), hint, font=LABEL_FONT, fill=hint_color, anchor="mm")


def find_button_devices() -> list[evdev.InputDevice]:
    devices = []
    for path in evdev.list_devices():
        try:
            device = evdev.InputDevice(path)
        except OSError:
            continue
        keys = device.capabilities().get(evdev.ecodes.EV_KEY, [])
        codes = {item[0] if isinstance(item, tuple) else item for item in keys}
        if K1_CODE in codes or K2_CODE in codes:
            devices.append(device)
        else:
            device.close()
    return devices


def run(display, devices, bridge: MqttBridge | None) -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), DESKTOP)
    draw = ImageDraw.Draw(image)

    selector = selectors.DefaultSelector()
    for device in devices:
        selector.register(device, selectors.EVENT_READ)

    started_at: float | None = None
    active_route: dict | None = None
    active_splits: list[dict] = []
    results: list[dict] = []
    split_count = 0
    last_split: float | None = None
    best_time: float | None = None
    finished_at: float | None = None
    finish_time: float | None = None
    finish_is_best = False
    attempt_started_wall: datetime | None = None
    last_segment_at: float | None = None
    k2_down_at: float | None = None
    k2_reset_done = False
    last_k1_at: float | None = None
    reset_notice_until = 0.0
    last_draw = 0.0

    try:
        while selector.get_map():
            now = time.monotonic()
            events = selector.select(timeout=0.05)

            for key, _ in events:
                device = key.fileobj
                try:
                    for event in device.read():
                        if event.type != EV_KEY:
                            continue
                        if event.code == K1_CODE:
                            if event.value != 1 or finish_time is not None:
                                continue
                            if (
                                last_k1_at is not None
                                and now - last_k1_at < K1_DEBOUNCE_SECONDS
                            ):
                                continue

                            last_k1_at = now
                            if started_at is None:
                                route = bridge.route if bridge is not None else None
                                if (
                                    route
                                    and route.get("category_id") is not None
                                    and route.get("splits")
                                ):
                                    active_route = dict(route)
                                    active_splits = [dict(split) for split in route["splits"]]
                                else:
                                    active_route = None
                                    active_splits = [
                                        {"id": None, "name": f"Split {index + 1}"}
                                        for index in range(LOCAL_SPLITS)
                                    ]

                                started_at = now
                                attempt_started_wall = datetime.now(timezone.utc)
                                last_segment_at = now
                                results = []
                                split_count = 0
                                last_split = None
                                reset_notice_until = 0.0
                                print("Started:", route_label(active_route))
                            else:
                                split = active_splits[split_count]
                                cumulative = now - started_at
                                segment = now - (last_segment_at or started_at)
                                results.append(
                                    {
                                        "split_id": split.get("id"),
                                        "name": split.get("name", f"Split {split_count + 1}"),
                                        "segment_ms": int(segment * 1000),
                                        "cumulative_ms": int(cumulative * 1000),
                                    }
                                )
                                split_count += 1
                                last_segment_at = now
                                last_split = cumulative
                                print(
                                    f"Split {split_count}/{len(active_splits)}: "
                                    f"{format_time(cumulative)}"
                                )

                                if split_count >= len(active_splits):
                                    finish_time = cumulative
                                    finished_at = now
                                    finish_is_best = (
                                        best_time is None or finish_time < best_time
                                    )
                                    if finish_is_best:
                                        best_time = finish_time
                                        print(f"New best: {format_time(finish_time)}")
                                    else:
                                        print(
                                            f"Finished: {format_time(finish_time)} "
                                            f"(best {format_time(best_time)})"
                                        )

                                    if (
                                        bridge is not None
                                        and active_route is not None
                                        and active_route.get("category_id") is not None
                                        and all(result["split_id"] is not None for result in results)
                                    ):
                                        published = bridge.publish_run(
                                            {
                                                "type": "run_finished",
                                                "category_id": active_route["category_id"],
                                                "started_at": attempt_started_wall.isoformat(),
                                                "finished_at": datetime.now(timezone.utc).isoformat(),
                                                "total_ms": int(cumulative * 1000),
                                                "splits": [
                                                    {
                                                        "split_id": result["split_id"],
                                                        "name": result["name"],
                                                        "position": index,
                                                        "segment_ms": result["segment_ms"],
                                                        "cumulative_ms": result["cumulative_ms"],
                                                    }
                                                    for index, result in enumerate(results)
                                                ],
                                            }
                                        )
                                        print(
                                            "Run published"
                                            if published
                                            else "Run queued until MQTT reconnects"
                                        )
                                    else:
                                        print("Run complete (no loaded category to publish)")

                        elif event.code == K2_CODE:
                            if event.value == 1 and k2_down_at is None:
                                k2_down_at = now
                                k2_reset_done = False
                            elif event.value == 0:
                                k2_down_at = None
                                k2_reset_done = False
                except OSError:
                    print(f"Device disconnected: {device.path}")
                    selector.unregister(device)
                    device.close()

            if (
                k2_down_at is not None
                and not k2_reset_done
                and now - k2_down_at >= RESET_HOLD_SECONDS
            ):
                started_at = None
                active_route = None
                active_splits = []
                results = []
                split_count = 0
                last_split = None
                finish_time = None
                finished_at = None
                finish_is_best = False
                k2_reset_done = True
                last_k1_at = None
                reset_notice_until = now + 0.8
                print("Reset")

            if (
                finish_time is not None
                and finished_at is not None
                and now - finished_at >= FINISH_DISPLAY_SECONDS
            ):
                started_at = None
                active_route = None
                active_splits = []
                results = []
                split_count = 0
                last_split = None
                finish_time = None
                finished_at = None
                finish_is_best = False
                last_k1_at = None
                print("Ready for next run")

            running = started_at is not None and finish_time is None
            finished = finish_time is not None
            elapsed = (
                finish_time
                if finish_time is not None
                else now - started_at
                if started_at is not None
                else 0.0
            )
            held_for = (
                now - k2_down_at
                if k2_down_at is not None and not k2_reset_done and not finished
                else None
            )
            reset_notice = now < reset_notice_until
            flash_on = (
                True
                if not finished or finish_is_best
                else int((now - finished_at) / FLASH_INTERVAL) % 2 == 0
            )

            if active_splits:
                total_splits = len(active_splits)
                display_route = active_route
            elif bridge is not None and bridge.route:
                total_splits = len(bridge.route.get("splits", [])) or LOCAL_SPLITS
                display_route = bridge.route
            else:
                total_splits = LOCAL_SPLITS
                display_route = None

            if now - last_draw >= FRAME_INTERVAL:
                draw_frame(
                    draw,
                    elapsed,
                    running,
                    finished,
                    finish_is_best,
                    flash_on,
                    split_count,
                    total_splits,
                    last_split,
                    best_time,
                    held_for,
                    reset_notice,
                    route_label(display_route),
                )
                display.display(image)
                last_draw = now

    finally:
        selector.close()


def main() -> None:
    devices = find_button_devices()
    if not devices:
        raise SystemExit("No K1/K2 USB encoder found")

    bridge = None
    try:
        bridge = MqttBridge()
        bridge.start()
    except Exception as exc:
        print(f"MQTT unavailable, running local timer only: {exc}")

    try:
        from luma.core.interface.serial import spi
        from luma.lcd.device import ili9341
    except ImportError as exc:
        raise SystemExit("Display libraries are missing; run uv sync") from exc

    serial = spi(
        port=SPI_PORT,
        device=SPI_DEVICE,
        bus_speed_hz=SPI_SPEED_HZ,
        gpio_DC=DC_PIN,
        gpio_RST=RST_PIN,
    )
    display = ili9341(
        serial,
        width=PANEL_WIDTH,
        height=PANEL_HEIGHT,
        rotate=PANEL_ROTATE,
    )

    print("K1 = start/split | hold K2 2.5s = reset | Ctrl+C to stop")
    try:
        run(display, devices, bridge)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        display.cleanup()
        for device in devices:
            device.close()
        if bridge is not None:
            bridge.stop()


if __name__ == "__main__":
    main()
