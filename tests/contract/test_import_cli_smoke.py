from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class ImportCliSmokeTests(unittest.TestCase):
    def test_01_module_import_smoke(self):
        modules = (
            "research_system",
            "research_system.shared.config",
            "research_system.shared.youtube_api",
            "research_system.discovery",
            "research_system.discovery.topic_scan",
            "research_system.discovery.market_scan",
            "research_system.competitor_research",
            "research_system.competitor_research.video_probe",
            "research_system.competitor_research.dataset",
            "research_system.topic_decision",
            "research_system.content_development",
            "research_system.production_handoff",
        )
        for module in modules:
            with self.subTest(module=module):
                __import__(module)

    def test_02_module_version_entry_point(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "src")
        result = subprocess.run([sys.executable, "-m", "research_system", "--version"], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertEqual("1.0.0", result.stdout.strip())

    def test_03_status_entry_point(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "src")
        result = subprocess.run([sys.executable, "-m", "research_system", "status"], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        payload = json.loads(result.stdout)
        self.assertEqual("READY", payload["shared_core_readiness"])
        self.assertEqual("READY", payload["modules"]["market_discovery"]["topic_scan"])
        self.assertEqual("READY", payload["modules"]["competitor_research"]["video_probe"])
        self.assertEqual("READY", payload["modules"]["market_discovery"]["market_scan"])
        self.assertEqual("READY", payload["modules"]["competitor_research"]["dataset_build"])
        self.assertEqual("READY", payload["modules"]["topic_decision"])
        self.assertEqual("READY", payload["modules"]["content_development"])
        self.assertEqual("READY", payload["modules"]["production_handoff"])
        self.assertEqual("EXTERNAL_UNCHANGED", payload["modules"]["production_system_youtube_auto"])
        self.assertEqual("NOT_IMPLEMENTED", payload["modules"]["learning_system"])

    def test_04_phase4_cli_help(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "src")
        commands = (
            [sys.executable, "-m", "research_system", "discover", "topic-scan", "--help"],
            [sys.executable, "-m", "research_system", "competitor", "video-probe", "--help"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(0, result.returncode)
            self.assertIn("--output-dir", result.stdout)
            self.assertIn("--anchor-time", result.stdout)

    def test_05_missing_key_has_nonzero_exit_and_no_secret_echo(self):
        env = {key: value for key, value in os.environ.items() if key not in {"YOUTUBE_API_KEY", "YOUTUBE_API_KEYS"}}
        env["PYTHONPATH"] = str(ROOT / "src")
        result = subprocess.run([sys.executable, "-m", "research_system", "discover", "topic-scan", "--query", "fixture"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("key pool", result.stderr)


if __name__ == "__main__":
    unittest.main()
