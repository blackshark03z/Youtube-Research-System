from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from research_system.production_handoff.service import export_handoff
from research_system.production_package.high_depth import validate_high_depth_project
from research_system.production_package.service import export_operator_package
from research_system.shared.storage.atomic import atomic_write_json
from tests.fixtures.high_depth_fixture import build_high_depth_project
from tests.fixtures.phase6_fixture import FIXED_CLOCK


def build(output_root: Path) -> dict:
    if output_root.exists():
        raise FileExistsError(f"fixture output already exists: {output_root}")
    output_root.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="research-v1.1-fixtures-") as raw_temp:
        temp = Path(raw_temp)
        valid_project, valid_manifest, _ = build_high_depth_project(temp / "valid")
        export_handoff(
            valid_project,
            workspace_root=temp / "valid",
            portfolio_id="fixture_portfolio",
            export_relative_root=f"{valid_manifest['workspace_location']}/production_handoff",
            clock=FIXED_CLOCK,
        )
        valid_report = validate_high_depth_project(valid_project)
        export_operator_package(
            valid_project,
            valid_project / "production_handoff/v1",
            output_root / "valid_high_depth_fixture_output",
            clock=FIXED_CLOCK,
        )

        invalid_project, _, _ = build_high_depth_project(temp / "invalid", repeated=True)
        invalid_report = validate_high_depth_project(invalid_project)
        atomic_write_json(output_root / "invalid_padding_blocked_fixture_report.json", invalid_report, fsync=True)

    summary = {
        "schema": "research-v1.1-release-fixtures/v1",
        "valid_high_depth_verdict": valid_report["overall_verdict"],
        "invalid_padding_verdict": invalid_report["overall_verdict"],
        "valid_profile": valid_report["selected_format_profile"],
        "invalid_padding_gate": invalid_report["gates"]["anti_padding"]["status"],
        "external_apis_called": False,
        "media_generated": False,
        "canonical_content_project_created": False,
    }
    atomic_write_json(output_root / "FIXTURE_SUMMARY.json", summary, fsync=True)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Build deterministic v1.1.0 release fixture reports.")
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output_root), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
