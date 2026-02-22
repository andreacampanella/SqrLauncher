#!/usr/bin/env python3
"""
SqrLaunch — Minimal touch app launcher for square displays
Configure apps via apps.json (list of .desktop filenames or manual entries)

Install: sudo apt install python3-pygame
Run:     python3 sqrlaunch.py [/path/to/apps.json]
"""

import pygame
import sys
import os
import json
import subprocess
import math
import time
from datetime import datetime

# ── Layout ────────────────────────────────────────────────────
MARGIN = 10
TOPBAR_HEIGHT = 80
COLS = 4
SWIPE_THRESHOLD = 50

# ── Colors ────────────────────────────────────────────────────
BG = (18, 16, 22)
CELL_BG = (25, 23, 30)
TEXT = (140, 130, 150)
TEXT_DIM = (70, 65, 80)
CLOCK_COLOR = (190, 185, 200)
ACCENT = (140, 150, 180)
GLOW_ALPHA = 45
BT_BLUE = (60, 120, 255)
BT_RED = (255, 70, 70)
WIFI_GREEN = (80, 220, 120)
WIFI_RED = (255, 70, 70)
WIFI_DIM = (40, 38, 48)
TEMP_OK = (140, 200, 140)
TEMP_WARN = (255, 200, 80)
TEMP_HOT = (255, 80, 80)


# ── System status readers ─────────────────────────────────────

def _get_cpu_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return int(f.read().strip()) / 1000.0
    except:
        return None


def _get_wifi_signal():
    """Returns signal quality 0-100, or -1 if disconnected."""
    try:
        with open("/proc/net/wireless") as f:
            lines = f.readlines()
        if len(lines) >= 3:
            parts = lines[2].split()
            # link quality is field 2, e.g. "70."
            qual = float(parts[2].rstrip("."))
            return max(0, min(100, int(qual * 100 / 70)))
    except:
        pass
    return -1


def _get_bt_powered():
    try:
        out = subprocess.check_output(
            ["bluetoothctl", "show"], stderr=subprocess.DEVNULL, timeout=1
        ).decode()
        for line in out.split("\n"):
            if "Powered:" in line:
                return "yes" in line.lower()
    except:
        pass
    return False

# ── Icon theme search ─────────────────────────────────────────
ICON_DIRS = [
    "/usr/share/icons/PiXtrix",
    "/usr/share/icons/hicolor",
    "/usr/share/icons/AdwaitaLegacy",
    "/usr/share/icons/Adwaita",
    "/usr/share/icons/PiXflat",
    "/usr/share/icons/PiX",
    "/usr/share/icons/gnome",
    "/usr/share/pixmaps",
]
ICON_SIZES = ["128x128", "96x96", "64x64", "48x48", "32x32"]
ICON_CATS = ["apps", "actions", "legacy", "places", "devices", "categories", "mimetypes"]
_icon_cache = {}


def _find_icon(name):
    if not name:
        return None
    if name in _icon_cache:
        return _icon_cache[name]
    if os.path.isfile(name):
        _icon_cache[name] = name
        return name
    base = os.path.splitext(name)[0]
    for d in ICON_DIRS:
        if not os.path.isdir(d):
            continue
        for sz in ICON_SIZES:
            for cat in ICON_CATS:
                for ext in (".png", ".svg"):
                    p = os.path.join(d, sz, cat, base + ext)
                    if os.path.isfile(p):
                        _icon_cache[name] = p
                        return p
        for ext in (".png", ".svg", ".xpm"):
            p = os.path.join(d, base + ext)
            if os.path.isfile(p):
                _icon_cache[name] = p
                return p
    _icon_cache[name] = None
    return None


def _load_icon(name, size):
    path = _find_icon(name)
    if not path:
        return None
    try:
        s = pygame.image.load(path)
        return pygame.transform.smoothscale(s, (size, size))
    except:
        return None


# ── .desktop parser ───────────────────────────────────────────

def _parse_desktop(filename):
    for d in ["/usr/share/applications",
              os.path.expanduser("~/.local/share/applications"),
              "/usr/local/share/applications"]:
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            print(f"  [desktop] found: {p}")
            break
    else:
        print(f"  [desktop] NOT FOUND in any search dir: {filename}")
        return None
    name = icon = exe = None
    hidden = False
    try:
        with open(p, "r", errors="replace") as f:
            active = False
            for line in f:
                line = line.strip()
                if line == "[Desktop Entry]":
                    active = True
                    continue
                if line.startswith("[") and active:
                    break
                if not active:
                    continue
                if line.startswith("Name=") and not name:
                    name = line[5:]
                elif line.startswith("Icon="):
                    icon = line[5:]
                elif line.startswith("Exec="):
                    exe = line[5:]
                    for c in ["%f","%F","%u","%U","%d","%D","%n","%N","%i","%c","%k","%v","%m"]:
                        exe = exe.replace(c, "")
                    exe = exe.strip()
                elif line == "NoDisplay=true":
                    hidden = True
    except Exception as e:
        print(f"  [desktop] PARSE ERROR {p}: {e}")
        return None
    if hidden:
        print(f"  [desktop] SKIP (NoDisplay): {filename}")
        return None
    if not name or not exe:
        print(f"  [desktop] SKIP (missing Name={name} Exec={exe}): {filename}")
        return None
    print(f"  [desktop] OK: {name} | icon={icon} | exec={exe}")
    return {"name": name, "icon": icon or "", "command": exe}


# ── Fallback icon (simple shapes) ─────────────────────────────

def _draw_fallback(surf, rect, color):
    cx, cy = rect.centerx, rect.centery
    s = min(rect.w, rect.h) // 4
    pygame.draw.rect(surf, color,
                     (cx - s, cy - s, s * 2, s * 2),
                     width=2, border_radius=6)


# ══════════════════════════════════════════════════════════════

class SqrLaunch:
    def __init__(self, config_path=None):
        pygame.init()
        self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        self.W = self.screen.get_width()
        self.H = self.screen.get_height()
        pygame.display.set_caption("SqrLaunch")
        self.clock = pygame.time.Clock()

        # Config path
        if config_path is None:
            config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apps.json")
        if not os.path.isfile(config_path):
            config_path = os.path.expanduser("~/.sqrlaunch/apps.json")
        self.config_path = config_path

        # Layout
        self.cols = COLS
        self._calc_grid()

        # Load apps + icons
        self.apps = self._load_apps()
        self._load_icons()
        self._calc_pages()

        # State
        self.page = 0
        self.pressed = -1
        self.press_pos = (0, 0)
        self.drag_dx = 0
        self.dragging = False
        self.glow_idx = -1
        self.glow_t = 0

        # System status (polled every 1s)
        self.sys_last = 0
        self.cpu_temp = None
        self.wifi_signal = -1
        self.bt_on = False

        # Fonts
        self.font_clock = pygame.font.SysFont("monospace", 40, bold=True)
        self.font_status = pygame.font.SysFont("monospace", 28, bold=True)
        self.font_label = pygame.font.SysFont("monospace",
                                               max(14, min(20, self.cell // 7)))

    # ── Layout ────────────────────────────────────────────────

    def _calc_grid(self):
        aw = self.W - MARGIN * 2
        ah = self.H - TOPBAR_HEIGHT - MARGIN * 2
        self.cell = aw // self.cols
        self.rows = max(1, ah // self.cell)
        if self.rows * self.cell > ah:
            self.cell = ah // self.rows
        gw = self.cols * self.cell
        gh = self.rows * self.cell
        self.gx = (self.W - gw) // 2
        self.gy = TOPBAR_HEIGHT + (ah - gh) // 2

    def _calc_pages(self):
        self.per_page = self.cols * self.rows
        self.pages = max(1, math.ceil(len(self.apps) / self.per_page))

    # ── App loading ───────────────────────────────────────────

    def _discover_apps(self):
        """Scan all .desktop files and return launchable apps, sorted by name."""
        search_dirs = [
            "/usr/share/applications",
            os.path.expanduser("~/.local/share/applications"),
            "/usr/local/share/applications",
        ]
        seen = set()
        apps = []
        for d in search_dirs:
            if not os.path.isdir(d):
                continue
            for filename in sorted(os.listdir(d)):
                if not filename.endswith(".desktop") or filename in seen:
                    continue
                seen.add(filename)
                a = _parse_desktop(filename)
                if a:
                    apps.append(a)
        apps.sort(key=lambda a: a.get("name", "").lower())
        print(f"Auto-discovered {len(apps)} apps from {len(seen)} .desktop files")
        return apps

    def _load_apps(self):
        print(f"Config: {self.config_path}")

        # If config exists, use it
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path) as f:
                    entries = json.load(f).get("apps", [])
            except Exception as e:
                print(f"Config error: {e}")
                entries = []
            if entries:
                print(f"Entries in config: {len(entries)}")
                apps = []
                for e in entries:
                    if isinstance(e, str):
                        print(f"Resolving: {e}")
                        a = _parse_desktop(e)
                        if a:
                            apps.append(a)
                    elif isinstance(e, dict):
                        print(f"Manual entry: {e.get('name', '?')}")
                        apps.append(e)
                print(f"Loaded {len(apps)} apps from config")
                return apps

        # No config or empty — auto-discover
        print("No apps.json found — auto-discovering installed apps...")
        apps = self._discover_apps()
        if apps:
            # Save discovered apps so user can edit later
            self._save_discovered(apps)
        return apps

    def _save_discovered(self, apps):
        """Write discovered apps to config so user can customize."""
        entries = []
        for a in apps:
            # Find the .desktop filename if we can, otherwise save as dict
            name = a.get("name", "")
            cmd = a.get("command", "")
            # Try to find matching .desktop
            found_desktop = None
            for d in ["/usr/share/applications",
                      os.path.expanduser("~/.local/share/applications"),
                      "/usr/local/share/applications"]:
                if not os.path.isdir(d):
                    continue
                for fn in os.listdir(d):
                    if not fn.endswith(".desktop"):
                        continue
                    p = os.path.join(d, fn)
                    try:
                        with open(p, "r", errors="replace") as f:
                            for line in f:
                                if line.strip().startswith("Name=") and line.strip()[5:] == name:
                                    found_desktop = fn
                                    break
                        if found_desktop:
                            break
                    except:
                        pass
                if found_desktop:
                    break
            entries.append(found_desktop if found_desktop else
                           {"name": name, "icon": a.get("icon", ""), "command": cmd})
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w") as f:
                json.dump({"apps": entries}, f, indent=2)
            print(f"Saved discovered apps to {self.config_path}")
        except Exception as e:
            print(f"Could not save config: {e}")

    def _load_icons(self):
        sz = max(48, int(self.cell * 0.5))
        print(f"Loading icons at {sz}px...")
        for a in self.apps:
            icon_name = a.get("icon", "")
            s = _load_icon(icon_name, sz)
            a["_surf"] = s
            if icon_name:
                path = _find_icon(icon_name)
                if path:
                    print(f"  [icon] {icon_name} → {path}")
                else:
                    print(f"  [icon] {icon_name} → NOT FOUND (using fallback)")

    # ── Label wrapping ────────────────────────────────────────

    def _wrap(self, text, max_w):
        if self.font_label.size(text)[0] <= max_w:
            return [text]
        words = text.split()
        if len(words) == 1:
            for i in range(len(text), 0, -1):
                if self.font_label.size(text[:i] + "…")[0] <= max_w:
                    return [text[:i] + "…"]
            return [text[:2] + "…"]
        # Word wrap into 2 lines
        l1 = ""
        rest = list(words)
        while rest:
            t = (l1 + " " + rest[0]).strip()
            if self.font_label.size(t)[0] <= max_w:
                l1 = t
                rest.pop(0)
            else:
                break
        if not l1:
            l1 = words[0]
            for i in range(len(l1), 0, -1):
                if self.font_label.size(l1[:i] + "…")[0] <= max_w:
                    l1 = l1[:i] + "…"
                    break
            rest = words[1:]
        l2 = " ".join(rest)
        if l2 and self.font_label.size(l2)[0] > max_w:
            for i in range(len(l2), 0, -1):
                if self.font_label.size(l2[:i] + "…")[0] <= max_w:
                    l2 = l2[:i] + "…"
                    break
        return [l1] + ([l2] if l2 else [])

    # ── Input ─────────────────────────────────────────────────

    def handle_input(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_q):
                return False

            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.press_pos = ev.pos
                self.drag_dx = 0
                self.dragging = True
                self.pressed = self._hit(ev.pos)

            elif ev.type == pygame.MOUSEMOTION and self.dragging:
                self.drag_dx = ev.pos[0] - self.press_pos[0]
                if abs(self.drag_dx) > 12:
                    self.pressed = -1  # cancel tap

            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                if not self.dragging:
                    continue
                self.dragging = False
                if abs(self.drag_dx) > SWIPE_THRESHOLD:
                    if self.drag_dx < 0 and self.page < self.pages - 1:
                        self.page += 1
                    elif self.drag_dx > 0 and self.page > 0:
                        self.page -= 1
                elif self.pressed >= 0:
                    self.glow_idx = self.pressed
                    self.glow_t = pygame.time.get_ticks()
                    self._launch(self.apps[self.pressed])
                self.pressed = -1
                self.drag_dx = 0
        return True

    def _hit(self, pos):
        c = (pos[0] - self.gx) // self.cell
        r = (pos[1] - self.gy) // self.cell
        if 0 <= c < self.cols and 0 <= r < self.rows:
            i = self.page * self.per_page + r * self.cols + c
            if i < len(self.apps):
                return i
        return -1

    def _launch(self, app):
        cmd = os.path.expanduser(app.get("command", ""))
        if not cmd:
            return
        print(f"Launch: {cmd}")
        try:
            subprocess.Popen(cmd, shell=True, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            print(f"Error: {e}")

    # ── Drawing ───────────────────────────────────────────────

    def draw(self):
        now = pygame.time.get_ticks()
        self.screen.fill(BG)

        # ── Topbar ─────────────────────────────────────────────
        # Poll system status every 1s
        if now - self.sys_last >= 1000:
            self.sys_last = now
            self.cpu_temp = _get_cpu_temp()
            self.wifi_signal = _get_wifi_signal()
            self.bt_on = _get_bt_powered()

        # Clock (left)
        dt = datetime.now()
        ts = self.font_clock.render(dt.strftime("%H:%M"), True, CLOCK_COLOR)
        self.screen.blit(ts, (12, (TOPBAR_HEIGHT - ts.get_height()) // 2))

        # ── Status icons (right, vertically centered) ─────────
        ry = TOPBAR_HEIGHT // 2  # vertical center
        rx = self.W - 14

        # CPU temp
        if self.cpu_temp is not None:
            t = self.cpu_temp
            tc = TEMP_OK if t < 60 else (TEMP_WARN if t < 75 else TEMP_HOT)
            tmp = self.font_status.render(f"{t:.0f}°C", True, tc)
            rx -= tmp.get_width()
            self.screen.blit(tmp, (rx, ry - tmp.get_height() // 2))
            rx -= 20

        # Bluetooth icon (filled circle with B)
        bt_color = BT_BLUE if self.bt_on else BT_RED
        pygame.draw.circle(self.screen, bt_color, (rx - 14, ry), 18)
        bl = self.font_status.render("B", True, (255, 255, 255))
        self.screen.blit(bl, (rx - 14 - bl.get_width() // 2, ry - bl.get_height() // 2))
        rx -= 48

        # WiFi bars (5 bars, tallest = 36px to match clock)
        bar_w = 6
        bar_gap = 4
        n_bars = 5
        wifi_total_w = n_bars * bar_w + (n_bars - 1) * bar_gap
        bx = rx - wifi_total_w
        connected = self.wifi_signal >= 0
        # Map signal 0-100 to how many bars are "filled" (1-5)
        if connected:
            filled = max(1, min(5, int(self.wifi_signal / 20) + 1))
        else:
            filled = 0
        for i in range(n_bars):
            h = 10 + i * 7  # heights: 10, 17, 24, 31, 38
            bx_i = bx + i * (bar_w + bar_gap)
            by_i = ry + 19 - h  # bottom-aligned
            if not connected:
                c = WIFI_RED if i == 0 else WIFI_DIM
            elif i < filled:
                c = WIFI_GREEN
            else:
                c = WIFI_DIM
            pygame.draw.rect(self.screen, c, (bx_i, by_i, bar_w, h), border_radius=2)

        # ── App tiles ─────────────────────────────────────────
        start = self.page * self.per_page
        gap = 4
        pad = 8

        for slot in range(self.per_page):
            idx = start + slot
            r = slot // self.cols
            c = slot % self.cols
            x = self.gx + c * self.cell
            y = self.gy + r * self.cell
            rect = pygame.Rect(x + gap, y + gap,
                               self.cell - gap * 2, self.cell - gap * 2)

            if idx >= len(self.apps):
                pygame.draw.rect(self.screen, CELL_BG, rect, border_radius=12)
                continue

            app = self.apps[idx]
            color = ACCENT
            is_pressed = (idx == self.pressed)

            # Glow fade (on launch)
            glow = 0.0
            if idx == self.glow_idx and (now - self.glow_t) < 350:
                glow = 1.0 - (now - self.glow_t) / 350.0

            # Tile background
            if is_pressed:
                bg = (color[0] // 3, color[1] // 3, color[2] // 3)
                shrink = max(2, self.cell // 40)
                rect = rect.inflate(-shrink * 2, -shrink * 2)
            else:
                bg = (color[0] // 7, color[1] // 7, color[2] // 7)

            # Glow halo
            if glow > 0.05:
                gs = pygame.Surface((rect.w + 16, rect.h + 16), pygame.SRCALPHA)
                a = int(glow * GLOW_ALPHA)
                pygame.draw.rect(gs, (color[0], color[1], color[2], a),
                                 (0, 0, gs.get_width(), gs.get_height()),
                                 border_radius=16)
                self.screen.blit(gs, (rect.x - 8, rect.y - 8))

            pygame.draw.rect(self.screen, bg, rect, border_radius=12)
            border = color if is_pressed else (color[0] // 3, color[1] // 3, color[2] // 3)
            pygame.draw.rect(self.screen, border, rect, width=1, border_radius=12)

            # Icon + label zones
            inner_w = rect.w - pad * 2
            lbl_h = self.font_label.get_height() * 2 + 4
            icon_h = rect.h - lbl_h - pad * 2
            icon_area = pygame.Rect(rect.x + pad, rect.y + pad, inner_w, icon_h)
            lbl_top = rect.y + rect.h - lbl_h - pad + 2

            # Icon
            surf = app.get("_surf")
            if surf:
                iw, ih = surf.get_size()
                self.screen.blit(surf, (icon_area.x + (icon_area.w - iw) // 2,
                                        icon_area.y + (icon_area.h - ih) // 2))
            else:
                _draw_fallback(self.screen, icon_area, color)

            # Label
            lines = self._wrap(app.get("name", "?"), inner_w)
            lh = self.font_label.get_height()
            for li, lt in enumerate(lines[:2]):
                ls = self.font_label.render(lt, True, color)
                self.screen.blit(ls, (rect.x + (rect.w - ls.get_width()) // 2,
                                       lbl_top + li * (lh + 1)))

        # ── Page dots ─────────────────────────────────────────
        if self.pages > 1:
            dy = self.gy + self.rows * self.cell + 14
            sp = 18
            sx = self.W // 2 - (self.pages - 1) * sp // 2
            for i in range(self.pages):
                if i == self.page:
                    pygame.draw.circle(self.screen, CLOCK_COLOR, (sx + i * sp, dy), 4)
                else:
                    pygame.draw.circle(self.screen, TEXT_DIM, (sx + i * sp, dy), 3)

        pygame.display.flip()

    # ── Run ───────────────────────────────────────────────────

    def run(self):
        running = True
        while running:
            running = self.handle_input()
            self.draw()
            self.clock.tick(30)
        pygame.quit()


if __name__ == "__main__":
    cfg = sys.argv[1] if len(sys.argv) > 1 else None
    SqrLaunch(config_path=cfg).run()
