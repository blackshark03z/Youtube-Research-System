from __future__ import annotations

from pathlib import Path

from research_system.offline_flow import run_offline_flow


def test_full_offline_workflow_with_fsync_and_export(tmp_path: Path) -> None:
    result = run_offline_flow(tmp_path / "phase6")
    assert result["status"] == "OFFLINE_PASS"
    assert (tmp_path / "phase6" / result["handoff_location"] / "production_handoff.json").is_file()
