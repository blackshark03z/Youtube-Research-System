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
            "research_system.competitor_research",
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
        self.assertEqual("0.1.0", result.stdout.strip())

    def test_03_status_entry_point(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "src")
        result = subprocess.run([sys.executable, "-m", "research_system", "status"], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        payload = json.loads(result.stdout)
        self.assertEqual("READY", payload["shared_core_readiness"])
        self.assertEqual("NOT_MIGRATED", payload["modules"]["market_discovery"])
        self.assertEqual("NOT_MIGRATED", payload["modules"]["production_handoff"])


if __name__ == "__main__":
    unittest.main()

