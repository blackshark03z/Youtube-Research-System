from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


def load_wrapper(name: str):
    path = ROOT / name
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Phase4WrapperTests(unittest.TestCase):
    def test_topic_wrapper_is_thin_and_warning_is_stderr_only(self):
        module = load_wrapper("youtube_topic_opportunity_scan.py")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["youtube_topic_opportunity_scan.py", "--query", "fixture"]), patch.object(module, "build_youtube_client", return_value=object()), patch.object(module, "run_topic_scan", return_value=[]), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(0, module.main())
        self.assertEqual("", stdout.getvalue())
        self.assertIn("legacy command still works", stderr.getvalue())
        self.assertIn("no removal date", stderr.getvalue())

    def test_probe_wrapper_is_thin_and_warning_is_stderr_only(self):
        module = load_wrapper("youtube_competitor_probe.py")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["youtube_competitor_probe.py", "--video-id", "VIDTARGET01"]), patch.object(module, "build_youtube_client", return_value=object()), patch.object(module, "run_video_probe", return_value=[]), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(0, module.main())
        self.assertEqual("", stdout.getvalue())
        self.assertIn("legacy command still works", stderr.getvalue())
        self.assertIn("no removal date", stderr.getvalue())

    def test_market_wrapper_delegates_and_warning_is_stderr_only(self):
        module = load_wrapper("yt_market_scan.py")
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["yt_market_scan.py", "--queries-file", str(ROOT / "market_queries.csv")]),
            patch.object(module, "build_youtube_client", return_value=object()),
            patch.object(module, "run_market_scan", return_value=[]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(0, module.main())
        self.assertIn("OUTPUT_DIR=", stdout.getvalue())
        self.assertNotIn("DEPRECATION", stdout.getvalue())
        self.assertIn("DEPRECATION", stderr.getvalue())

    def test_dataset_wrapper_delegates_and_warning_is_stderr_only(self):
        module = load_wrapper("youtube_competitor_dataset.py")
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["youtube_competitor_dataset.py", "collect", "--channel", "@fixture", "--no-zip"]),
            patch.object(module, "build_youtube_client", return_value=object()),
            patch.object(module, "run_dataset_build", return_value=[]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(0, module.main())
        self.assertIn("OUTPUT_DIR=", stdout.getvalue())
        self.assertNotIn("DEPRECATION", stdout.getvalue())
        self.assertIn("DEPRECATION", stderr.getvalue())
