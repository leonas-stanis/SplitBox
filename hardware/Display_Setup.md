# SplitBox Display Setup

This folder is for the Raspberry Pi 5 hardware tests. The web app lives at the
repository root and does not import anything from here.

## Display test

`display_test.py` drives the Waveshare 2.4" ILI9341 SPI display:

- Green timer from `0.0` to `5.0` seconds.
- Gold timer from `5.0` to `10.0` seconds.
- Stops at `10.0`, then flashes between `10.0` and `DONE`.
- `Ctrl+C` exits and cleans up the display.

The buttons are not used by this test yet.

The panel is natively 320x240 landscape. The driver is configured with
`width=320, height=240, rotate=1`, which gives a logical 240x320 portrait
display for the drawing code.

## Pi setup

Install the build tools and the shared `lgpio` library. These are needed to
build the Python `lgpio`/`rpi-lgpio` packages on the Pi:

```bash
sudo apt update
sudo apt install -y swig build-essential python3-dev liblgpio-dev
```

If `uv` is not already installed:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Enable SPI:

```bash
sudo raspi-config nonint do_spi 0
sudo usermod -aG spi,gpio "$USER"
sudo reboot
```

After reconnecting, verify the SPI device and your groups:

```bash
ls -l /dev/spidev0.0
groups
```

## Wiring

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

## Run

On the Pi:

```bash
cd ~/SplitBox/hardware
uv sync
uv run python display_test.py
```

`uv` creates `hardware/.venv` and installs `luma.lcd`, Pillow, `spidev` and
`rpi-lgpio`. The `rpi-lgpio` package provides the `RPi.GPIO` API through
`lgpio` on Pi 5.

## Troubleshooting

### `SPI device not found`

SPI is not enabled. Run:

```bash
sudo raspi-config nonint do_spi 0
sudo reboot
```

Then check:

```bash
ls -l /dev/spidev0.0
grep -nE 'spi|dtparam' /boot/firmware/config.txt
```

The config should contain `dtparam=spi=on`.

### `Failed to build lgpio` / `cannot find -llgpio`

Install the missing build dependencies:

```bash
sudo apt update
sudo apt install -y swig build-essential python3-dev liblgpio-dev
cd ~/SplitBox/hardware
rm -rf .venv
uv sync
```

### The display stays blank

- Check the 3.3V power and ground connections.
- Check MOSI, SCLK, CE0, DC GPIO25 and RST GPIO27 against the table.
- Confirm `/dev/spidev0.0` exists.
- Confirm your user is in the `spi` and `gpio` groups.

### Colours look wrong

If red and green are swapped, add `bgr=True` to the `ili9341(...)` call in
`display_test.py`.

### Screen orientation is wrong

Change `PANEL_ROTATE` in `display_test.py` to `0`, `1`, `2` or `3`.
