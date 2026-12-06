"""Local display + button timer test for the SplitBox hardware deck.

Run on the Raspberry Pi 5:
    cd hardware
    uv run python timer_test.py

K1 starts the timer and records splits. Hold K2 for 2.5 seconds to reset.
The display is a 320x240 landscape SplitBox window. This test is local only;
MQTT/cloud sync comes later.
"""

from __future__ import annotations

import selectors
import time

from PIL import Image, ImageDraw

from display_test import (
    DC_PIN,
    RST_PIN,
    SPI_DEVICE,
    SPI_PORT,
    SPI_SPEED_HZ,
    load_font,
)

WIDTH = 320
HEIGHT = 240
PANEL_WIDTH = 320
PANEL_HEIGHT = 240
PANEL_ROTATE = 0

BLACK = (0, 0, 0)
PAPER = (247, 240, 225)
DESKTOP = (203, 191, 169)
DESKTOP_DOT = (193, 180, 156)
INK = (36, 29, 19)
DIM = (120, 107, 88)
GREEN = (46, 125, 50)
GOLD = (194, 138, 0)
WHITE = (255, 255, 255)
RAINBOW = [
    (97, 187, 70),
    (253, 184, 39),
    (245, 130, 31),
    (224, 58, 62),
    (150, 61, 151),
    (0, 157, 220),
]

EV_KEY = 1
RESET_HOLD_SECONDS = 2.5
FRAME_INTERVAL = 0.1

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


def draw_desktop(draw: ImageDraw.ImageDraw) -> None:
    draw.rectangle((0, 0, WIDTH, HEIGHT), fill=DESKTOP)
    for y in range(0, HEIGHT, 8):
        for x in range(0, WIDTH, 8):
            if ((x // 8) + (y // 8)) % 2 == 0:
                draw.rectangle((x, y, x + 7, y + 7), fill=DESKTOP_DOT)


def draw_window(draw: ImageDraw.ImageDraw, title: str) -> None:
    # Classic Mac window with a hard shadow, rainbow strip and pinstriped bar.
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
    split_count: int,
    last_split: float | None,
    k2_held_for: float | None,
    reset_notice: bool,
) -> None:
    draw_desktop(draw)
    draw_window(draw, "SplitBox Timer")

    if reset_notice:
        status = "RESET"
        color = GOLD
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

    draw.text((WIDTH // 2, 50), status, font=LABEL_FONT, fill=color, anchor="mm")
    draw.text(
        (WIDTH // 2, 92),
        format_time(elapsed if running else 0),
        font=TIME_FONT,
        fill=color,
        anchor="mm",
    )

    draw.text((22, 137), f"SPLITS  {split_count:02d}", font=SPLIT_FONT, fill=INK, anchor="lm")
    draw.text(
        (298, 137),
        f"LAST  {format_time(last_split)}",
        font=SPLIT_FONT,
        fill=DIM,
        anchor="rm",
    )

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


def run(display, devices, buttons: dict[int, str]) -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), DESKTOP)
    draw = ImageDraw.Draw(image)

    selector = selectors.DefaultSelector()
    for device in devices:
        selector.register(device, selectors.EVENT_READ)

    started_at: float | None = None
    split_count = 0
    last_split: float | None = None
    k2_down_at: float | None = None
    k2_reset_done = False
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

                        name = buttons.get(event.code)
                        if name is None:
                            continue

                        if name == "K1" and event.value == 1:
                            if started_at is None:
                                started_at = now
                                split_count = 0
                                last_split = None
                                reset_notice_until = 0.0
                                print("Started")
                            else:
                                split_count += 1
                                last_split = now - started_at
                                print(f"Split {split_count}: {format_time(last_split)}")

                        elif name == "K2":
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
                split_count = 0
                last_split = None
                k2_reset_done = True
                reset_notice_until = now + 0.8
                print("Reset")

            held_for = (
                now - k2_down_at
                if k2_down_at is not None and not k2_reset_done
                else None
            )
            running = started_at is not None
            elapsed = now - started_at if started_at is not None else 0.0
            reset_notice = now < reset_notice_until

            if now - last_draw >= FRAME_INTERVAL:
                draw_frame(
                    draw,
                    elapsed,
                    running,
                    split_count,
                    last_split,
                    held_for,
                    reset_notice,
                )
                display.display(image)
                last_draw = now

    finally:
        selector.close()


def main() -> None:
    try:
        from evdev import ecodes
        from button_test import find_button_devices
    except ImportError as exc:
        raise SystemExit(
            "Button libraries are missing. Run this on the Pi with:\n"
            "  cd hardware\n"
            "  uv sync"
        ) from exc

    devices = find_button_devices()
    if not devices:
        print("No button input detected from K1 or K2.")
        print("Check the USB encoder and run: uv run python button_test.py")
        return

    try:
        from luma.core.interface.serial import spi
        from luma.lcd.device import ili9341
    except ImportError as exc:
        raise SystemExit(
            "Display libraries are missing. Run this on the Pi with:\n"
            "  cd hardware\n"
            "  uv sync"
        ) from exc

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

    buttons = {
        ecodes.BTN_TRIGGER: "K1",
        ecodes.BTN_THUMB: "K2",
    }

    print("K1 = start/split | hold K2 2.5s = reset | Ctrl+C to stop")
    try:
        run(display, devices, buttons)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        display.cleanup()
        for device in devices:
            device.close()


if __name__ == "__main__":
    main()
