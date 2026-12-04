"""Panel detection and canvas geometry.

Run from the repository root:

    python3 -B -m unittest discover -s tests

-B matters when the checkout is the installed plugin folder: the shell reloads
the plugin whenever a __pycache__ directory appears in it.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.dont_write_bytecode = True

from daemon import config  # noqa: E402


def _tiny_dfr_button(panel_w: int, units: int, start: int) -> tuple[float, float]:
    """(left edge, width) of a button, as tiny-dfr 0.3.8 computes it.

    Reference for src/main.rs: virtual buttons share the panel after 16 px of
    spacing between each pair.
    """
    spacing = 16
    unit_w = (panel_w - spacing * (units - 1)) / units
    left = float(int(start * (unit_w + spacing)))
    width = unit_w + int((units - start - 1) * (unit_w + spacing))
    return left, width


def _import_in_subprocess(panel_w: str | None) -> dict:
    """Import config and layout fresh, so their import-time constants follow
    the given OMARCHY_TOUCHBAR_PANEL_WIDTH."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop(config.PANEL_W_ENV, None)
    if panel_w is not None:
        env[config.PANEL_W_ENV] = panel_w
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(REPO)!r})\n"
        "from daemon import config, layout\n"
        "print(json.dumps({\n"
        "    'panel_w': config.PANEL_W, 'source': config.PANEL_W_SOURCE,\n"
        "    'canvas_w': config.CANVAS_W, 'canvas_x0': config.CANVAS_X0,\n"
        "    'config_text': config.config_text(),\n"
        "    'pad': layout.PAD, 'act_x': layout.ACT_X, 'cell_w': layout.CELL_W,\n"
        "    'sys_x': layout.SYS_X, 'sys_w': layout.SYS_W,\n"
        "    'ctrl_x': layout.CTRL_X, 'ctrl_w': layout.CTRL_W,\n"
        "    'drawer_x': layout.DRAWER_X, 'drawer_w': layout.DRAWER_W,\n"
        "}))\n"
    )
    out = subprocess.run(
        [sys.executable, "-B", "-c", code],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(out.stdout)


class FakeDrm:
    """A /sys/class/drm lookalike: cards with a driver link and connectors."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def card(self, name: str, driver: str) -> None:
        target = self.root / "drivers" / driver
        target.mkdir(parents=True, exist_ok=True)
        (self.root / name / "device").mkdir(parents=True)
        os.symlink(target, self.root / name / "device" / "driver")

    def connector(self, name: str, modes: str | None) -> None:
        (self.root / name).mkdir(parents=True)
        if modes is not None:
            (self.root / name / "modes").write_text(modes)


class DetectPanelWidthTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.drm = FakeDrm(Path(tmp.name))

    def detect(self) -> int | None:
        return config.detect_panel_width(self.drm.root)

    def test_reads_the_long_side_of_the_rotated_appletbdrm_mode(self) -> None:
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", "60x2008\n")
        self.assertEqual(self.detect(), 2008)

    def test_reads_a_2170_px_panel(self) -> None:
        self.drm.card("card1", "appletbdrm")
        self.drm.connector("card1-USB-1", "60x2170\n")
        self.assertEqual(self.detect(), 2170)

    def test_uses_the_first_listed_mode(self) -> None:
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", "60x2008\n60x1004\n")
        self.assertEqual(self.detect(), 2008)

    def test_ignores_other_drivers(self) -> None:
        self.drm.card("card1", "i915")
        self.drm.connector("card1-eDP-1", "3072x1920\n1920x1200\n")
        self.assertIsNone(self.detect())

    def test_picks_the_touch_bar_among_other_cards(self) -> None:
        self.drm.card("card1", "i915")
        self.drm.connector("card1-eDP-1", "3072x1920\n")
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", "60x2008\n")
        self.assertEqual(self.detect(), 2008)

    def test_missing_drm_directory(self) -> None:
        self.assertIsNone(config.detect_panel_width(self.drm.root / "missing"))

    def test_no_cards(self) -> None:
        self.assertIsNone(self.detect())

    def test_connector_without_a_modes_file(self) -> None:
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", None)
        self.assertIsNone(self.detect())

    def test_empty_modes_file(self) -> None:
        # What the connector shows before the panel has been probed.
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", "")
        self.assertIsNone(self.detect())

    def test_malformed_modes_file(self) -> None:
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", "garbage\n")
        self.assertIsNone(self.detect())

    def test_skips_a_bad_connector_for_a_good_one(self) -> None:
        self.drm.card("card2", "appletbdrm")
        self.drm.connector("card2-USB-1", "")
        self.drm.connector("card2-USB-2", "60x2008\n")
        self.assertEqual(self.detect(), 2008)


class CanvasGeometryTest(unittest.TestCase):
    def test_2170_panel_keeps_the_original_canvas(self) -> None:
        self.assertEqual(config.canvas_geometry(2170), (2079, 91))

    def test_2008_panel_canvas_is_the_whole_panel(self) -> None:
        self.assertEqual(config.canvas_geometry(2008), (2008, 0))

    def test_no_esc_canvas_matches_tiny_dfr_button(self) -> None:
        # Below 2170 px tiny-dfr adds no esc, so our Stretch = 23 button is the
        # only one; the canvas must be exactly that button or it gets cropped.
        for panel_w in (2008, 2000, 1900):
            with self.subTest(panel_w=panel_w):
                left, width = _tiny_dfr_button(panel_w, config.STRETCH, 0)
                self.assertEqual(config.canvas_geometry(panel_w), (int(width), int(left)))

    def test_canvas_fits_inside_the_panel(self) -> None:
        for panel_w in (2170, 2008):
            with self.subTest(panel_w=panel_w):
                canvas_w, x0 = config.canvas_geometry(panel_w)
                self.assertGreaterEqual(x0, 0)
                self.assertLessEqual(x0 + canvas_w, panel_w)


class PanelWidthSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(config.PANEL_W_ENV, None)

    def test_detected_width(self) -> None:
        with mock.patch.object(config, "detect_panel_width", return_value=2008):
            self.assertEqual(config._panel_width(), (2008, "drm"))

    def test_falls_back_to_2170_when_nothing_is_detected(self) -> None:
        with mock.patch.object(config, "detect_panel_width", return_value=None):
            self.assertEqual(config._panel_width(), (2170, "default"))

    def test_env_override_wins_over_detection(self) -> None:
        os.environ[config.PANEL_W_ENV] = "2170"
        with mock.patch.object(config, "detect_panel_width", return_value=2008):
            self.assertEqual(config._panel_width(), (2170, "env"))

    def _panel_width_with_stderr(self, override: str) -> tuple[tuple[int, str], str]:
        os.environ[config.PANEL_W_ENV] = override
        err = io.StringIO()
        with mock.patch.object(config, "detect_panel_width", return_value=2008), \
                contextlib.redirect_stderr(err):
            result = config._panel_width()
        return result, err.getvalue()

    def test_valid_env_override_is_silent(self) -> None:
        for override in ("2170", " 2008 ", "1000", "4000"):
            with self.subTest(override=override):
                result, err = self._panel_width_with_stderr(override)
                self.assertEqual(result, (int(override), "env"))
                self.assertEqual(err, "")

    def test_invalid_env_override_warns_and_falls_back_to_detection(self) -> None:
        for override in ("wide", "2008.5", "0", "-2008", "999", "4001"):
            with self.subTest(override=override):
                result, err = self._panel_width_with_stderr(override)
                self.assertEqual(result, (2008, "drm"))
                self.assertIn(f"ignoring {config.PANEL_W_ENV}={override!r}", err)
                self.assertIn("between 1000 and 4000", err)

    def test_empty_env_override_is_ignored_silently(self) -> None:
        result, err = self._panel_width_with_stderr("  ")
        self.assertEqual(result, (2008, "drm"))
        self.assertEqual(err, "")


class ImportedGeometryTest(unittest.TestCase):
    """The constants the renderer, layout and hit-testing read at import."""

    def test_2170_panel(self) -> None:
        g = _import_in_subprocess("2170")
        self.assertEqual(
            (g["panel_w"], g["source"], g["canvas_w"], g["canvas_x0"]),
            (2170, "env", 2079, 91),
        )
        self.assertIn("IconWidth = 2079, IconHeight = 60", g["config_text"])

    def test_2008_panel(self) -> None:
        g = _import_in_subprocess("2008")
        self.assertEqual(
            (g["panel_w"], g["source"], g["canvas_w"], g["canvas_x0"]),
            (2008, "env", 2008, 0),
        )
        self.assertIn("IconWidth = 2008, IconHeight = 60", g["config_text"])

    def test_invalid_override_is_logged_and_not_used(self) -> None:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        env[config.PANEL_W_ENV] = "-5"
        code = (
            "import sys\n"
            f"sys.path.insert(0, {str(REPO)!r})\n"
            "from daemon import config\n"
            "print(config.PANEL_W_SOURCE, config.CANVAS_W)\n"
        )
        out = subprocess.run(
            [sys.executable, "-B", "-c", code],
            env=env, check=True, capture_output=True, text=True,
        )
        source, canvas_w = out.stdout.split()
        self.assertNotEqual(source, "env")
        self.assertGreater(int(canvas_w), 0)
        self.assertIn(f"ignoring {config.PANEL_W_ENV}='-5'", out.stderr)

    def test_layout_fills_the_canvas_exactly(self) -> None:
        for panel_w in ("2170", "2008"):
            with self.subTest(panel_w=panel_w):
                g = _import_in_subprocess(panel_w)
                right_edge = g["canvas_w"] - g["pad"]
                self.assertAlmostEqual(g["ctrl_x"] + g["ctrl_w"], right_edge)
                self.assertAlmostEqual(g["drawer_x"] + g["drawer_w"], right_edge)
                self.assertLess(g["sys_x"] + g["sys_w"], g["ctrl_x"])
                self.assertGreater(g["sys_x"], g["act_x"])

    def test_2008_cells_still_fit_the_largest_icon(self) -> None:
        # action_icon_size is clamped to 16-50 px.
        g = _import_in_subprocess("2008")
        self.assertGreater(g["cell_w"], 50)


if __name__ == "__main__":
    unittest.main()
