"""Simple SPI display test for the Waveshare 2.4" ILI9341 screen.

Run this on the Raspberry Pi 5, not on the Mac:
    cd hardware
    uv run python display_test.py

The timer runs green from 0-5 seconds, turns gold from 5-10 seconds, then
stops at 10.0 and flashes between "10.0" and "DONE" until Ctrl+C.
"""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# The panel is natively 320x240 landscape; rotate=1 makes it 240x320 portrait.
WIDTH = 240
HEIGHT = 320
PANEL_WIDTH = 320
PANEL_HEIGHT = 240
PANEL_ROTATE = 1

BLACK = (0, 0, 0)
GREEN = (0, 255, 0)
GOLD = (255, 215, 0)
WHITE = (230, 230, 230)
DIM = (80, 80, 80)

GOLD_AT = 5.0
TOTAL_SECONDS = 10.0
FLASH_HZ = 2.0
FRAME_DELAY = 0.1

# Pi 5 SPI/display wiring from the project README.
SPI_PORT = 0
SPI_DEVICE = 0
SPI_SPEED_HZ = 32_000_000
DC_PIN = 25
RST_PIN = 27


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


TITLE_FONT = load_font(16)
LABEL_FONT = load_font(14)
TIMER_FONT = load_font(64)


def draw_frame(
    image: Image.Image,
    draw: ImageDraw.ImageDraw,
    elapsed: float,
    done: bool,
    flash_on: bool,
) -> None:
    color = GREEN if elapsed < GOLD_AT else GOLD
    status = "RUNNING" if elapsed < GOLD_AT else "DONE" if done else "GOLD"
    display_time = min(elapsed, TOTAL_SECONDS)

    draw.rectangle((0, 0, WIDTH, HEIGHT), fill=BLACK)
    draw.text((WIDTH // 2, 26), "SPLITBOX", font=TITLE_FONT, fill=WHITE, anchor="mm")
    draw.text((WIDTH // 2, 48), "DISPLAY TEST", font=LABEL_FONT, fill=DIM, anchor="mm")
    draw.text((WIDTH // 2, 82), status, font=LABEL_FONT, fill=color, anchor="mm")

    timer_text = f"{display_time:04.1f}"
    if done and not flash_on:
        timer_text = "DONE"
    draw.text((WIDTH // 2, 160), timer_text, font=TIMER_FONT, fill=color, anchor="mm")

    bar_x, bar_y = 30, 245
    bar_w, bar_h = WIDTH - 60, 12
    draw.rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), outline=color, width=2)
    fill_w = int(bar_w * (display_time / TOTAL_SECONDS))
    if fill_w > 4:
        draw.rectangle(
            (bar_x + 2, bar_y + 2, bar_x + fill_w - 2, bar_y + bar_h - 2),
            fill=color,
        )

    draw.text(
        (WIDTH // 2, 282),
        f"{display_time:04.1f} / {TOTAL_SECONDS:.1f} s",
        font=LABEL_FONT,
        fill=DIM,
        anchor="mm",
    )


def run(device) -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), BLACK)
    draw = ImageDraw.Draw(image)
    started_at = time.monotonic()

    while True:
        elapsed = min(time.monotonic() - started_at, TOTAL_SECONDS)
        done = elapsed >= TOTAL_SECONDS
        flash_on = (
            int((time.monotonic() - started_at) * FLASH_HZ * 2) % 2 == 0
            if done
            else True
        )

        draw_frame(image, draw, elapsed, done, flash_on)
        device.display(image)
        time.sleep(FRAME_DELAY)


def main() -> None:
    try:
        from luma.core.interface.serial import spi
        from luma.lcd.device import ili9341
    except ImportError as exc:
        raise SystemExit(
            "Display libraries are missing. Run this on the Pi with:\n"
            "  cd hardware\n"
            "  uv run python display_test.py"
        ) from exc

    serial = spi(
        port=SPI_PORT,
        device=SPI_DEVICE,
        bus_speed_hz=SPI_SPEED_HZ,
        gpio_DC=DC_PIN,
        gpio_RST=RST_PIN,
    )
    device = ili9341(
        serial,
        width=PANEL_WIDTH,
        height=PANEL_HEIGHT,
        rotate=PANEL_ROTATE,
    )

    try:
        run(device)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        device.cleanup()


if __name__ == "__main__":
    main()
