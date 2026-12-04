"""How frames reach tiny-dfr, and how Fn is learned from Hyprland.

Run from the repository root:

    python3 -B -m unittest discover -s tests
"""

from __future__ import annotations

import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.dont_write_bytecode = True

from daemon import config, daemon, hypr  # noqa: E402


class ConfigTextTest(unittest.TestCase):
    def test_icon_resolves_to_the_frame(self) -> None:
        # tiny-dfr looks a file icon up as /etc/tiny-dfr/{name}.svg.
        self.assertIn(f'Icon = "{config.FRAME_ICON}"', config.config_text())
        self.assertEqual(
            config.TINY_DFR_DIR / f"{config.FRAME_ICON}.svg", config.SVG_PATH
        )

    def test_media_button_has_no_action(self) -> None:
        media = config.config_text().split("MediaLayerKeys", 1)[1].split("]", 1)[0]
        self.assertNotIn("Action", media)


class PublishTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_frame_is_not_world_readable(self) -> None:
        path = self.dir / "frame.svg"
        daemon._write_atomic(path, b"<svg/>")
        self.assertEqual(path.read_bytes(), b"<svg/>")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["frame.svg"])

    def test_poke_only_reads_the_config(self) -> None:
        cfg = self.dir / "config.toml"
        cfg.write_text("x")
        os.chmod(cfg, 0o444)
        before = cfg.stat()
        with mock.patch.object(config, "TINY_DFR_CONFIG", cfg):
            daemon._poke_config()
        after = cfg.stat()
        self.assertEqual(before.st_mtime_ns, after.st_mtime_ns)
        self.assertEqual(cfg.read_text(), "x")

    def test_config_match(self) -> None:
        cfg = self.dir / "config.toml"
        with mock.patch.object(config, "TINY_DFR_CONFIG", cfg):
            self.assertIsNone(daemon._config_matches())
            cfg.write_text(config.config_text())
            self.assertTrue(daemon._config_matches())
            cfg.write_text(config.config_text().replace("IconWidth", "IconWidht"))
            self.assertFalse(daemon._config_matches())


class FnTest(unittest.TestCase):
    def test_transitions_wake_the_main_loop(self) -> None:
        h = hypr.Hyprland()
        calls = []
        h.on_fn = lambda: calls.append(h.fn_down)
        h._set_fn(True)
        h._set_fn(True)
        h._set_fn(False)
        self.assertEqual(calls, [True, False])

    def test_a_lost_release_does_not_stick(self) -> None:
        h = hypr.Hyprland()
        h._set_fn(True)
        self.assertTrue(h.fn_down)
        h._fn_since = time.monotonic() - hypr.FN_STUCK_SECONDS - 1
        self.assertFalse(h.fn_down)

    def test_binds_only_emit_events(self) -> None:
        self.assertIn("code:472", hypr._FN_BINDS)
        self.assertIn("non_consuming = true", hypr._FN_BINDS)
        self.assertEqual(hypr._FN_BINDS.count("hl.dsp.event("), 2)
        self.assertNotIn("exec", hypr._FN_BINDS)


if __name__ == "__main__":
    unittest.main()
