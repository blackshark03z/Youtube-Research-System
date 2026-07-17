from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from research_system.shared.storage import atomic_write_json, recover_atomic_temps


class FilesystemDurabilityTests(unittest.TestCase):
    def test_fsync_atomic_json(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            atomic_write_json(path, {"state": "complete"}, fsync=True)
            self.assertEqual('{"state":"complete"}\n', path.read_text(encoding="utf-8"))

    def test_recovery_cleans_stale_temp_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "state.json"
            target.write_text("stable", encoding="utf-8")
            stale = Path(temp_dir) / "state.json.interrupted.tmp"
            stale.write_text("partial", encoding="utf-8")
            recover_atomic_temps(target)
            self.assertEqual("stable", target.read_text(encoding="utf-8"))
            self.assertFalse(stale.exists())

