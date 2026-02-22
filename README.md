# SqrLaunch

Minimal touch-first app launcher built for square displays. Designed for Raspberry Pi with GPIO LCD touchscreens (720×720, 480×480, etc), but works on any resolution.

No desktop environment needed — just Python and pygame.

![Python](https://img.shields.io/badge/python-3.7+-blue) ![License](https://img.shields.io/badge/license-MIT-green) ![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi-red)

## What it does

- Grid of app tiles with system icons, tap to launch
- Swipe left/right to page through apps
- Topbar with clock, CPU temp, WiFi signal bars, Bluetooth status
- Auto-discovers installed apps from `.desktop` files on first run
- Fullscreen, no window chrome, no mouse cursor needed

## What it doesn't do

No settings panels, no widgets, no notification system. It launches apps. That's it.

## Install

```bash
sudo apt install python3-pygame
git clone https://github.com/youruser/sqrlaunch.git
cd sqrlaunch
```

## Run

```bash
python3 sqrlaunch.py
```

On first launch with no `apps.json`, SqrLaunch auto-discovers all installed apps and generates one for you. Edit it to reorder, remove, or add custom entries. Delete it to re-discover.

Press `Esc` or `Q` to exit.

## Configuration

SqrLaunch looks for `apps.json` in this order:

1. Next to `sqrlaunch.py`
2. `~/.sqrlaunch/apps.json`

If neither exists, it scans `/usr/share/applications/`, `~/.local/share/applications/`, and `/usr/local/share/applications/` for all launchable `.desktop` files, sorts them alphabetically, and saves the result to `apps.json`.

### Format

```json
{
  "apps": [
    "lxterminal.desktop",
    "chromium.desktop",
    "firefox.desktop",

    {"name": "My Script", "icon": "utilities-terminal", "command": "python3 ~/myscript.py"},
    {"name": "Shutdown", "icon": "system-shutdown", "command": "sudo shutdown -h now"}
  ]
}
```

### Entry types

**String** — a `.desktop` filename. SqrLaunch finds the file, pulls `Name`, `Icon`, and `Exec` from it automatically. Apps with `NoDisplay=true` are skipped.

**Object** — a manual entry for custom commands, scripts, or system actions:

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Display label |
| `command` | yes | Shell command to run |
| `icon` | no | Icon theme name (e.g. `firefox`, `utilities-terminal`) or full path to PNG/SVG |

All tiles share a single accent color defined in `sqrlaunch.py` as `ACCENT`. Edit it to change the look of every tile at once.

### Icons

SqrLaunch searches these icon theme directories in order:

1. `/usr/share/icons/PiXtrix`
2. `/usr/share/icons/hicolor`
3. `/usr/share/icons/AdwaitaLegacy`
4. `/usr/share/icons/Adwaita`
5. `/usr/share/icons/PiXflat`
6. `/usr/share/icons/PiX`
7. `/usr/share/icons/gnome`
8. `/usr/share/pixmaps`

It looks for PNG and SVG files in size subdirectories (`128x128`, `96x96`, `64x64`, `48x48`, `32x32`) across categories (`apps`, `actions`, `legacy`, `places`, `devices`, `categories`, `mimetypes`). If no icon is found, a fallback rectangle is drawn.

## Layout

Edit constants at the top of `sqrlaunch.py`:

```python
TOPBAR_HEIGHT = 80   # px, status bar height
COLS = 4             # grid columns (3-6 work well)
SWIPE_THRESHOLD = 50 # px drag to trigger page change
```

The grid auto-calculates cell size and rows to fill the screen.

## Topbar status

Updated every second:

| Indicator | Source | Colors |
|-----------|--------|--------|
| Clock | `HH:MM` | — |
| CPU temp | `/sys/class/thermal/thermal_zone0/temp` | Green < 60°, Yellow < 75°, Red ≥ 75° |
| WiFi bars | `/proc/net/wireless` | 5 bars green when connected, red when disconnected |
| Bluetooth | `bluetoothctl show` | Blue circle = on, Red circle = off |

## Auto-start on boot

### With a desktop session (labwc/wayfire)

Add to `~/.config/labwc/autostart` (or equivalent):

```bash
python3 /home/pi/apps/sqrlaunch.py &
```

Optionally comment out the default panel and desktop:

```bash
# /usr/bin/lwrespawn /usr/bin/pcmanfm --desktop --profile LXDE-pi &
# /usr/bin/lwrespawn /usr/bin/wf-panel-pi &
```

### Systemd (headless with display)

```ini
# ~/.config/systemd/user/sqrlaunch.service
[Unit]
Description=SqrLaunch
After=graphical-session.target

[Service]
Type=simple
Environment=DISPLAY=:0
ExecStartPre=/bin/sleep 3
ExecStart=/usr/bin/python3 /home/pi/apps/sqrlaunch.py
Restart=on-failure

[Install]
WantedBy=graphical-session.target
```

```bash
systemctl --user enable sqrlaunch.service
systemctl --user start sqrlaunch.service
```

## Requirements

- Python 3.7+
- `python3-pygame`
- Raspberry Pi OS (Bookworm) or any Linux with standard icon themes
- `bluetoothctl` for BT status (optional)

## Files

```
sqrlaunch.py   — app launcher (auto-discovers apps on first run)
apps.json      — launcher configuration (auto-generated or manual)
```

## License

MIT
