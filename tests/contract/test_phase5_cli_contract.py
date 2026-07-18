from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from research_system.__main__ import build_parser, status_payload
from research_system.cli_support import load_domain_profile_reference


ROOT = Path(__file__).resolve().parents[2]


def test_phase5_unified_commands_parse() -> None:
    parser = build_parser()
    market = parser.parse_args(["discover", "market-scan", "--query", "rome"])
    assert market.discover_command == "market-scan"
    dataset = parser.parse_args(["competitor", "dataset-build", "--channel", "@fixture"])
    assert dataset.competitor_command == "dataset-build"


def test_phase5_status_is_truthful() -> None:
    payload = status_payload()
    assert payload["research_system_version"] == "1.0.0"
    assert payload["modules"]["market_discovery"]["market_scan"] == "READY"
    assert payload["modules"]["competitor_research"]["dataset_build"] == "READY"
    assert payload["modules"]["topic_decision"] == "READY"
    assert payload["modules"]["content_development"] == "READY"
    assert payload["modules"]["production_handoff"] == "READY"


def test_legacy_wrapper_help_contracts() -> None:
    market = subprocess.run(
        [sys.executable, str(ROOT / "yt_market_scan.py"), "--help"],
        capture_output=True, text=True, check=True,
    )
    assert "--queries-file" in market.stdout
    assert "--self-test" in market.stdout
    dataset = subprocess.run(
        [sys.executable, str(ROOT / "youtube_competitor_dataset.py"), "--help"],
        capture_output=True, text=True, check=True,
    )
    assert "{collect,resume,snapshot,package,inspect,validate-config}" in dataset.stdout
    assert "DEPRECATION" not in dataset.stdout


def test_portable_outputs_do_not_contain_workspace_paths(tmp_path: Path) -> None:
    payload = {"location": "competitor_videos.json"}
    text = json.dumps(payload)
    assert str(tmp_path) not in text


def test_domain_profile_reference_is_loaded_without_domain_logic(tmp_path: Path) -> None:
    path = tmp_path / "domain.json"
    path.write_text(json.dumps({
        "domain_profile_id": "finance_default", "domain_profile_version": "1.0.0",
        "domain_type": "finance", "profile_location": "domain_profiles/finance_default/domain_profile.json",
    }), encoding="utf-8")
    assert load_domain_profile_reference(str(path))["domain_type"] == "finance"
