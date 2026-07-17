from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_phase7_full_offline_acceptance(tmp_path: Path) -> None:
    output = tmp_path / "phase7"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/run_phase7_offline_acceptance.py"), "--output-root", str(output)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["status"] == "OFFLINE_PASS"
    assert payload["validated_schema_records"] >= 100
    assert payload["final_output_files"] == ["content.md", "production_handoff.json", "publishing_package.md"]
    assert not payload["youtube_auto_invoked"]
