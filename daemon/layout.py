"""Geometry for every Touch Bar state.

This module is the only place that knows pixel positions. The renderer draws
from these rects and the daemon hit-tests against the same rects, so a visual
and its touch zone cannot drift apart.

Canvas space is CANVAS_W x 60 (see config.py): 2079 px anchored at panel x = 91
on a 2170 px panel (after tiny-dfr's forced esc cell and its 16px gap), or the
whole 2008 px panel on machines with a physical Esc key. Everything right of
the workspaces stretches with the canvas width.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import CANVAS_H, CANVAS_W, MAX_WORKSPACES

# --- horizontal skeleton -----------------------------------------------------

PAD = 8.0
MENU_W = 56.0
# A wider gap after the menu keeps its large icon clear of the workspaces;
# the workspaces are 2 px narrower to pay for it, so five of them still end
# at x = 406, where the drawers and quick actions expect them to.
MENU_GAP = 16.0

WS_W = 62.0
WS_GAP = 4.0

ACT_GAP = 6.0

SYS_W = 236.0
SYS_GAP = 8.0
STACK_GAP = 12.0
STACK_W = (SYS_W - STACK_GAP) / 2

MENU_X = PAD
WS_X = MENU_X + MENU_W + MENU_GAP
ACT_X = 412.0

# The right end holds two buttons: the sun (opens the controls drawer) and
# mute. Each is as wide as a quick action with five workspaces and the mascot
# on, so they read as more cells: mascot + 8 actions on the left, sun + mute
# on the right, all one width across what is left after the system block.
_CELL_COUNT = 9
_CTRL_CELLS = 2
CELL_W = (
    CANVAS_W - PAD - ACT_X - SYS_W - SYS_GAP
    - ACT_GAP * (_CELL_COUNT + _CTRL_CELLS - 1)
) / (_CELL_COUNT + _CTRL_CELLS)
CTRL_W = _CTRL_CELLS * CELL_W + (_CTRL_CELLS - 1) * ACT_GAP
CTRL_X = CANVAS_W - PAD - CTRL_W
SYS_X = CTRL_X - SYS_GAP - SYS_W

DRAWER_X = ACT_X
DRAWER_W = CANVAS_W - PAD - DRAWER_X

# --- vertical skeleton -------------------------------------------------------

ROWS_Y = 0.0
ROWS_H = CANVAS_H

# --- action cells ------------------------------------------------------------

ACTION_ORDER = (
    "terminal",
    "browser",
    "files",
    "screenshot",
    "clipboard",
    "dictation",
    "theme",
    "backgrounds",
)

ACTION_LABELS = {
    "terminal": "Terminal",
    "browser": "Browser",
    "files": "Files",
    "screenshot": "Shot",
    "clipboard": "Clipboard",
    "dictation": "Dictate",
    "theme": "Theme",
    "backgrounds": "Wallpaper",
}


# --- Claude cell -------------------------------------------------------------

# The compact Claude mascot is the first cell after the workspaces when the
# feature is on; the quick actions follow it.


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.right and self.y <= py < self.bottom

    def inset(self, dx: float, dy: float | None = None) -> "Rect":
        dy = dx if dy is None else dy
        return Rect(self.x + dx, self.y + dy, self.w - 2 * dx, self.h - 2 * dy)


def clamped_fraction(rect: Rect, x: float, pad: float = 0.0) -> float:
    span = max(1.0, rect.w - 2 * pad)
    return max(0.0, min(1.0, (x - rect.x - pad) / span))


@dataclass(frozen=True)
class HomeLayout:
    menu: Rect
    workspaces: tuple[Rect, ...]
    actions: tuple[tuple[str, Rect], ...]
    system: Rect
    stack_left: Rect
    stack_right: Rect
    left_rows: tuple[Rect, ...]
    right_rows: tuple[Rect, ...]
    sun: Rect
    mute: Rect
    claude: Rect | None = None


def _build_home(count: int, claude: bool = False) -> HomeLayout:
    count = max(1, min(MAX_WORKSPACES, count))
    menu = Rect(MENU_X, 0, MENU_W, ROWS_H)

    ws_y = 8.0
    ws_h = ROWS_H - 2 * ws_y
    workspaces = tuple(
        Rect(WS_X + i * (WS_W + WS_GAP), ws_y, WS_W, ws_h) for i in range(count)
    )

    # More than five workspaces push the quick actions right; the system and
    # control blocks stay anchored to the right edge so the strip always ends
    # at the same pixel.
    act_x = max(ACT_X, workspaces[-1].right + ACT_GAP)
    act_w = SYS_X - ACT_GAP - act_x
    act_y = 5.0
    act_h = ROWS_H - 2 * act_y
    names = (("claude",) if claude else ()) + ACTION_ORDER
    cell_w = (act_w - ACT_GAP * (len(names) - 1)) / len(names)
    claude_rect = None
    actions = []
    for i, name in enumerate(names):
        x = act_x + i * (cell_w + ACT_GAP)
        if name == "claude":
            claude_rect = Rect(x, 0, cell_w, ROWS_H)
        else:
            actions.append((name, Rect(x, act_y, cell_w, act_h)))
    actions = tuple(actions)

    system = Rect(SYS_X, 0, SYS_W, ROWS_H)
    stack_left = Rect(SYS_X, 0, STACK_W, ROWS_H)
    stack_right = Rect(SYS_X + STACK_W + STACK_GAP, 0, STACK_W, ROWS_H)

    left_rows = (
        Rect(stack_left.x, 2, STACK_W, 27),
        Rect(stack_left.x, 31, STACK_W, 27),
    )
    right_rows = (
        Rect(stack_right.x, 2, STACK_W, 18),
        Rect(stack_right.x, 21, STACK_W, 18),
        Rect(stack_right.x, 40, STACK_W, 18),
    )

    sun = Rect(CTRL_X, act_y, CELL_W, act_h)
    mute = Rect(sun.right + ACT_GAP, act_y, CELL_W, act_h)

    return HomeLayout(
        menu=menu,
        workspaces=workspaces,
        actions=actions,
        system=system,
        stack_left=stack_left,
        stack_right=stack_right,
        left_rows=left_rows,
        right_rows=right_rows,
        sun=sun,
        mute=mute,
        claude=claude_rect,
    )


HOME = _build_home(5)
_HOMES: dict[tuple[int, bool], HomeLayout] = {(5, False): HOME}


def home(count: int | None = None, claude: bool = False) -> HomeLayout:
    key = (len(HOME.workspaces) if count is None else count, bool(claude))
    if key not in _HOMES:
        _HOMES[key] = _build_home(*key)
    return _HOMES[key]


# --- drawers -----------------------------------------------------------------

CONTROL_TRACK_H = 22.0
CONTROL_TRACK_Y = (CANVAS_H - CONTROL_TRACK_H) / 2

# Every drawer ends in a full-height close cell, like the home strip's buttons.
# The last ~30 px of the canvas sit under the panel's edge on real hardware, so
# the cell is centred where the home strip's mute icon is (which is visible),
# and drawer content stops DRAWER_END short of it. The controls drawer puts a
# matching mute cell just left of the close cell.
DRAWER_BTN_W = 56.0
_HOME_MUTE_CX = CTRL_X + CELL_W + ACT_GAP + CELL_W / 2
DRAWER_CLOSE = Rect(_HOME_MUTE_CX - DRAWER_BTN_W / 2, 5, DRAWER_BTN_W, CANVAS_H - 10)
DRAWER_END = DRAWER_CLOSE.x - 8
CONTROL_CLOSE = DRAWER_CLOSE
CONTROL_MUTE = Rect(DRAWER_END - DRAWER_BTN_W, 5, DRAWER_BTN_W, CANVAS_H - 10)

# Brightness and volume sit side by side, not stacked: the digitizer reports
# only X (see input.py), so two rows would be indistinguishable to a finger.
# Each column starts at its icon (the 0 % end, like the macOS slider) and ends
# where the next control begins, so the whole half is a forgiving drag zone.
# Each column: a large icon, the track, then the right-aligned percentage.
CONTROL_DIVIDER_X = 1178.0
_ICON_PAD = 34.0  # column start to icon centre, and icon centre to track
_VALUE_GAP = 76.0  # track end to the percentage's right edge
CONTROL_ICON1_CX = DRAWER_X + _ICON_PAD
CONTROL_ICON2_CX = CONTROL_DIVIDER_X + _ICON_PAD
CONTROL_VALUE2_X = CONTROL_MUTE.x - 20
CONTROL_TRACK_W = CONTROL_VALUE2_X - _VALUE_GAP - (CONTROL_ICON2_CX + _ICON_PAD)
TRACK1 = Rect(CONTROL_ICON1_CX + _ICON_PAD, CONTROL_TRACK_Y, CONTROL_TRACK_W, CONTROL_TRACK_H)
TRACK2 = Rect(CONTROL_ICON2_CX + _ICON_PAD, CONTROL_TRACK_Y, CONTROL_TRACK_W, CONTROL_TRACK_H)
CONTROL_VALUE1_X = TRACK1.right + _VALUE_GAP
CONTROL_ZONE1 = Rect(DRAWER_X, 0, CONTROL_DIVIDER_X - DRAWER_X, CANVAS_H)
CONTROL_ZONE2 = Rect(CONTROL_DIVIDER_X, 0, CONTROL_MUTE.x - CONTROL_DIVIDER_X, CANVAS_H)

WINDOW_CARD_H = 48.0
WINDOW_CARD_Y = 6.0
WINDOW_CARD_X = 420.0
WINDOW_CARD_GAP = 8.0
WINDOW_CLOSE = DRAWER_CLOSE
WINDOW_VISIBLE = 9
WINDOW_CARD_W = float(int(
    (DRAWER_END - WINDOW_CARD_X + WINDOW_CARD_GAP) / WINDOW_VISIBLE - WINDOW_CARD_GAP
))

VITALS_Y = 2.0
VITALS_H = 56.0
VITALS_X = 424.0
VITALS_GAP = 8.0
VITALS_W = float(int((DRAWER_END - VITALS_X + VITALS_GAP) / 6 - VITALS_GAP))
VITALS_CLOSE = DRAWER_CLOSE


# Claude drawer: the mascot stage and status text on the left (tap to jump to
# the session's terminal), session details on the right.
CLAUDE_STAGE = Rect(DRAWER_X + 4, 0, 150.0, CANVAS_H)
CLAUDE_TEXT_X = DRAWER_X + 150.0
CLAUDE_DETAILS_X = 1040.0
CLAUDE_CLOSE = DRAWER_CLOSE
CLAUDE_FOCUS_ZONE = Rect(DRAWER_X, 0, CLAUDE_DETAILS_X - DRAWER_X, CANVAS_H)
CLAUDE_DETAILS_ZONE = Rect(
    CLAUDE_DETAILS_X, 0, CLAUDE_CLOSE.x - CLAUDE_DETAILS_X, CANVAS_H
)


def window_card(index: int, scroll: float = 0.0) -> Rect:
    return Rect(
        WINDOW_CARD_X + index * (WINDOW_CARD_W + WINDOW_CARD_GAP) - scroll,
        WINDOW_CARD_Y,
        WINDOW_CARD_W,
        WINDOW_CARD_H,
    )


def vitals_card(index: int) -> Rect:
    return Rect(
        VITALS_X + index * (VITALS_W + VITALS_GAP), VITALS_Y, VITALS_W, VITALS_H
    )


# --- hit testing -------------------------------------------------------------


def hit_home(layout: HomeLayout, x: float, y: float) -> tuple[str, object] | None:
    if layout.menu.contains(x, y):
        return ("menu", None)
    for index, rect in enumerate(layout.workspaces):
        if rect.contains(x, y):
            return ("workspace", index)
    for name, rect in layout.actions:
        if rect.contains(x, y):
            return ("action", name)
    if layout.claude is not None and layout.claude.contains(x, y):
        return ("claude", None)
    if layout.system.contains(x, y):
        return ("system", None)
    # The strip end is split between the sun and mute buttons, margins included.
    if x >= CTRL_X - SYS_GAP / 2:
        if x < layout.mute.x - ACT_GAP / 2:
            return ("control", "sun")
        return ("control", "mute")
    return None


def hit_controls(x: float, y: float) -> tuple[str, object] | None:
    if CONTROL_CLOSE.contains(x, y):
        return ("drawer_close", None)
    if CONTROL_MUTE.contains(x, y):
        return ("drawer_mute", None)
    if CONTROL_ZONE1.contains(x, y):
        return ("drawer_brightness", clamped_fraction(TRACK1, x))
    if CONTROL_ZONE2.contains(x, y):
        return ("drawer_volume", clamped_fraction(TRACK2, x))
    return ("drawer_background", None)


def hit_windows(
    x: float, y: float, count: int, scroll: float
) -> tuple[str, object] | None:
    if WINDOW_CLOSE.contains(x, y):
        return ("drawer_close", None)
    for index in range(count):
        if window_card(index, scroll).contains(x, y):
            return ("window", index)
    return ("drawer_background", None)


def hit_vitals(x: float, y: float, count: int) -> tuple[str, object] | None:
    if VITALS_CLOSE.contains(x, y):
        return ("drawer_close", None)
    for index in range(count):
        if vitals_card(index).contains(x, y):
            return ("vitals_card", index)
    return ("drawer_background", None)


def hit_claude(x: float, y: float) -> tuple[str, object] | None:
    if CLAUDE_CLOSE.contains(x, y):
        return ("drawer_close", None)
    if CLAUDE_FOCUS_ZONE.contains(x, y):
        return ("claude_focus", None)
    if CLAUDE_DETAILS_ZONE.contains(x, y):
        return ("claude_details", None)
    return ("drawer_background", None)


def hit(state: str, x: float, y: float, *, windows: int = 0, scroll: float = 0.0):
    if state == "controls":
        return hit_controls(x, y)
    if state == "windows":
        return hit_windows(x, y, windows, scroll)
    if state == "vitals":
        return hit_vitals(x, y, 6)
    if state == "claude":
        return hit_claude(x, y)
    return hit_home(HOME, x, y)


def max_window_scroll(count: int) -> float:
    if count <= WINDOW_VISIBLE:
        return 0.0
    content = count * (WINDOW_CARD_W + WINDOW_CARD_GAP) - WINDOW_CARD_GAP
    viewport = WINDOW_VISIBLE * (WINDOW_CARD_W + WINDOW_CARD_GAP) - WINDOW_CARD_GAP
    return max(0.0, content - viewport)


def clamp_window_scroll(value: float, count: int) -> float:
    return max(0.0, min(max_window_scroll(count), value))
