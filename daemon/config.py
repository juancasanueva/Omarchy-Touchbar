"""Paths, constants and user settings for the Touch Bar daemon.

Everything here must stay import-safe on a machine without a Touch Bar: the
preview tool imports the renderer and layout through the same modules.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

APP_ID = "juancasanueva.touchbar"

# Touch Bar panels are 60 px tall and come in two widths:
#
# * 2170 px (MacBooks with a Touch Bar esc). tiny-dfr inserts an esc button at
#   index 0 of both layers, which with Stretch = 23 puts our single stretched
#   button at panel x = 91 with a width of 2079.
# * 2008 px (MacBookPro16,x: the 16" and the 2020 13" with a physical Esc key).
#   tiny-dfr only inserts esc when the panel is at least 2170 px wide, so our
#   button spans the whole panel.
#
# tiny-dfr draws the SVG at IconWidth x IconHeight, centred on the button and
# never scaled, so the canvas has to match the button exactly or its ends are
# cut off. All rendering happens in that canvas space.
DEFAULT_PANEL_W = 2170
CANVAS_H = 60
# Mirrors tiny-dfr's BUTTON_SPACING_PX.
_TINY_DFR_SPACING = 16
_TINY_DFR_ESC_MIN_W = 2170
# Set to a panel width to render for another machine (preview, testing).
PANEL_W_ENV = "OMARCHY_TOUCHBAR_PANEL_WIDTH"
# Real panels are 2008 or 2170 px; well below ~760 px the layout's cells would
# have negative widths. Overrides outside this range are ignored.
PANEL_W_MIN = 1000
PANEL_W_MAX = 4000
_DRM_DIR = Path("/sys/class/drm")


def detect_panel_width(drm_dir: Path = _DRM_DIR) -> int | None:
    """Width of the Touch Bar panel, from the appletbdrm connector's mode.

    The panel is mounted rotated, so the mode reads `60x2008`: the long side is
    the width.
    """
    try:
        cards = sorted(drm_dir.glob("card*/device/driver"))
    except OSError:
        return None
    for driver in cards:
        try:
            if driver.resolve().name != "appletbdrm":
                continue
        except OSError:
            continue
        card = driver.parent.parent
        for modes in sorted(drm_dir.glob(f"{card.name}-*/modes")):
            try:
                first = modes.read_text().split()[0]
                width = max(int(side) for side in first.split("x"))
            except (OSError, IndexError, ValueError):
                continue
            if width > 0:
                return width
    return None


def canvas_geometry(panel_w: int) -> tuple[int, int]:
    """(canvas width, panel x of the canvas) for a panel width."""
    if panel_w >= _TINY_DFR_ESC_MIN_W:
        # Esc + our Stretch = 23 button; values measured on the 2170 px panel.
        return 2079, 91
    # No esc: tiny-dfr's virtual button width times our stretch, plus the
    # spacing between the virtual buttons the stretch spans. tiny-dfr floors
    # the spanned part, then truncates the total to an integer width.
    units = STRETCH
    unit_w = (panel_w - _TINY_DFR_SPACING * (units - 1)) / units
    canvas_w = int(unit_w + math.floor((units - 1) * (unit_w + _TINY_DFR_SPACING)))
    return canvas_w, 0


def _panel_width() -> tuple[int, str]:
    """(width, source): source is "env", "drm" or "default"."""
    override = os.environ.get(PANEL_W_ENV, "").strip()
    if override:
        try:
            width = int(override)
        except ValueError:
            width = None
        if width is not None and PANEL_W_MIN <= width <= PANEL_W_MAX:
            return width, "env"
        print(
            f"touchbar: ignoring {PANEL_W_ENV}={override!r}: expected a whole "
            f"number of pixels between {PANEL_W_MIN} and {PANEL_W_MAX}",
            file=sys.stderr,
            flush=True,
        )
    detected = detect_panel_width()
    if detected:
        return detected, "drm"
    # Usually the appletbdrm driver has not bound yet. The daemon keeps looking
    # and restarts itself once the real panel turns up (see daemon.py).
    return DEFAULT_PANEL_W, "default"


# The media layer is a single stretched button whose SVG is our whole canvas.
# It must never carry an Action: tiny-dfr reloads the config on every repaint,
# which clears its touch map and would fire a half-pressed key.
STRETCH = 23

PANEL_W, PANEL_W_SOURCE = _panel_width()
CANVAS_W, CANVAS_X0 = canvas_geometry(PANEL_W)

# Nine workspaces fit before the quick actions get too narrow to label.
MAX_WORKSPACES = 9


def _home() -> Path:
    return Path(os.environ.get("HOME", "~")).expanduser()


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var)
    return Path(value).expanduser() if value else _home() / default


def _runtime_dir() -> Path:
    value = os.environ.get("XDG_RUNTIME_DIR")
    return Path(value) if value else Path(f"/run/user/{os.getuid()}")


STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state") / "omarchy-touchbar"
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / "omarchy-touchbar"
CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "omarchy-touchbar"
SETTINGS_PATH = CONFIG_DIR / "config.json"

# Theme switches are noticed by stat()ing colors.toml, but Omarchy's theme hook
# can ask for an immediate repaint by touching this file.
RUNTIME_DIR = _runtime_dir() / "omarchy-touchbar"
REFRESH_FILE = RUNTIME_DIR / "refresh"

THEME_COLORS = _home() / ".local/state/omarchy/current/theme/colors.toml"

# /etc/tiny-dfr and its config.toml stay root-owned: bin/install writes the
# config once (as root), and the daemon never writes there. tiny-dfr watches
# config.toml with inotify (IN_CLOSE, which includes a read-only close), so the
# daemon asks for a reload by opening the file for reading.
TINY_DFR_DIR = Path("/etc/tiny-dfr")
TINY_DFR_CONFIG = TINY_DFR_DIR / "config.toml"
TINY_DFR_BASE_CONFIG = Path("/usr/share/tiny-dfr/config.toml")
# The only path the daemon writes outside the user's home. bin/install creates
# it owned by the desktop user with group `nobody` and mode 2750: tiny-dfr
# reads icons as `nobody` after dropping privileges, and nobody else (no other
# account) can read the frames, which can show project and branch names.
# tiny-dfr resolves `Icon = "omarchy-touchbar/frame"` to FRAME_DIR/frame.svg.
FRAME_DIR = TINY_DFR_DIR / "omarchy-touchbar"
FRAME_ICON = "omarchy-touchbar/frame"
SVG_PATH = FRAME_DIR / "frame.svg"

HYPR_SOCKET_DIR = _runtime_dir() / "hypr"
HYPR_INSTANCE = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")

DEFAULT_SETTINGS: dict = {
    # Drawer auto-close, in milliseconds. 0 disables it.
    "idle_close_ms": 8000,
    # Maximum redraws per second. Every redraw is a full librsvg re-parse in
    # tiny-dfr, so this is a real budget, not a comfort setting.
    "max_fps": 12,
    # Slider resolution while dragging, in percent.
    "slider_step": 2,
    # Touch calibration. Set after first contact on real hardware if the
    # digitizer reports a mirrored or offset axis.
    "invert_x": False,
    "invert_y": False,
    "swap_xy": False,
    "x_offset": 0,
    # Stretch the digitizer's x range when it does not span the whole panel.
    "x_scale": 1.0,
    "y_offset": 0,
    # Workspaces shown on the left.
    "workspace_count": 5,
    "workspace_first": 1,
    # Show the app icon on window cards (a little slower to build, much faster
    # to scan).
    "window_icons": True,
    # Text labels under the quick-action icons. Off by default: the icons get
    # the whole cell, which is far easier to read on the strip.
    "action_labels": False,
    # Icon size in px when action_labels is false (16-50).
    "action_icon_size": 34,
    "font_family": "Adwaita Sans, Noto Sans, Liberation Sans, sans-serif",
    # How long the strip keeps sampling every second after the last touch
    # before dropping to a slow poll (and then stopping entirely).
    "busy_seconds": 30,
    "sleep_seconds": 300,
    # Claude Code mascot (see claude.py and bin/install-claude).
    "claude": True,
    # Open the Claude drawer by itself when Claude starts working, needs you,
    # or finishes. It closes again once Claude is back to idle.
    "claude_auto_open": True,
    # Idle walk loops played after a change before the mascot rests on a still
    # frame. Every animation frame is a tiny-dfr reload, so idle does not loop
    # forever; working/waiting/done always animate.
    "claude_idle_loops": 1,
    # Mascot colour: a #rrggbb value, or "accent" to follow the Omarchy theme.
    "claude_color": "#d97757",
    # Mascot height in px in its quick-action cell. 0 fills the cell; a size
    # (e.g. 34, like action_icon_size) sits it on a rounded cell with margins.
    "claude_size": 0,
}


CONFIG_MARKER = "# Generated by juancasanueva.touchbar."


def config_text() -> str:
    """The /etc/tiny-dfr/config.toml that bin/install writes (as root).

    Uses the same PascalCase schema as the package's own config. The primary
    layer keeps Fn working exactly as it does without us; the media layer is
    just our canvas, so the Touch Bar is a pure display. It only depends on
    the panel width, so it never has to change while the daemon runs.
    """
    f_keys = "\n".join(
        f'    {{ Text = "F{n}", Action = "F{n}" }},' for n in range(1, 13)
    )
    return "\n".join(
        [
            CONFIG_MARKER,
            "# Written by bin/install; bin/uninstall restores the previous config.",
            "",
            "MediaLayerDefault = true",
            "ShowButtonOutlines = false",
            # Pixel shift moves the image under our hit zones, and it also
            # changes the computed button width.
            "EnablePixelShift = false",
            'FontTemplate = ":bold"',
            "AdaptiveBrightness = true",
            "ActiveBrightness = 255",
            "DoublePressSwitchLayers = 0",
            "",
            "MediaLayerKeys = [",
            f'    {{ Icon = "{FRAME_ICON}", Stretch = {STRETCH}, '
            f"IconWidth = {CANVAS_W}, IconHeight = {CANVAS_H} }},",
            "]",
            "",
            "PrimaryLayerKeys = [",
            f_keys,
            "]",
            "",
        ]
    )


def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    if isinstance(raw, dict):
        for key, value in raw.items():
            if key in settings and isinstance(value, (bool, int, float, str)):
                settings[key] = value
    count = settings.get("workspace_count")
    if isinstance(count, int) and not isinstance(count, bool):
        settings["workspace_count"] = max(1, min(MAX_WORKSPACES, count))
    return settings


def ensure_dirs() -> None:
    for path in (STATE_DIR, CACHE_DIR, CONFIG_DIR, RUNTIME_DIR):
        path.mkdir(parents=True, exist_ok=True)
    # Claude Code session files (transcript paths, project names) live here.
    for path in (STATE_DIR, RUNTIME_DIR):
        try:
            path.chmod(0o700)
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    """`python3 -m daemon.config tiny-dfr-config`: print the config for bin/install."""
    args = sys.argv[1:] if argv is None else argv
    if args != ["tiny-dfr-config"]:
        print("usage: python3 -m daemon.config tiny-dfr-config", file=sys.stderr)
        return 2
    print(
        f"config: panel {PANEL_W} px ({PANEL_W_SOURCE}), canvas {CANVAS_W}x{CANVAS_H}",
        file=sys.stderr,
    )
    sys.stdout.write(config_text())
    return 0 if PANEL_W_SOURCE != "default" else 3


if __name__ == "__main__":
    sys.exit(main())
