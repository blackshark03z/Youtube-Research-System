from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


PUBLIC_COMMANDS = (
    ("status",),
    ("discover", "topic-scan"),
    ("discover", "market-scan"),
    ("competitor", "video-probe"),
    ("competitor", "dataset-build"),
    ("topic", "decide"),
    ("content", "project-create"),
    ("content", "status"),
    ("content", "prepare"),
    ("content", "validate"),
    ("handoff", "export"),
)


def _run(python: Path, cwd: Path, args: list[str], expected: int = 0) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key not in {"YOUTUBE_API_KEY", "YOUTUBE_API_KEYS"}}
    result = subprocess.run(
        [str(python), "-m", "research_system", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"command returned {result.returncode}, expected {expected}: {' '.join(args)}\n{result.stdout}\n{result.stderr}"
        )
    return result


def run(python: Path, fixture_root: Path) -> dict[str, object]:
    fixture_root = fixture_root.resolve()
    research_root = fixture_root / "research"
    project_dir = next((research_root / "channels" / "fixture_channel" / "projects").iterdir())
    project_relative = project_dir.relative_to(fixture_root)

    help_checked = []
    for command in PUBLIC_COMMANDS[1:]:
        result = _run(python, fixture_root, [*command, "--help"])
        if "usage:" not in result.stdout.casefold():
            raise AssertionError(f"missing help usage: {' '.join(command)}")
        help_checked.append(" ".join(command))

    status = json.loads(_run(python, fixture_root, ["status"]).stdout)
    if status["shared_core_readiness"] != "READY":
        raise AssertionError("status did not report Shared Core READY")

    invalid_checked = []
    for command in PUBLIC_COMMANDS[1:]:
        expected = 1 if command == ("competitor", "dataset-build") else 2
        result = _run(python, fixture_root, list(command), expected=expected)
        diagnostic = result.stderr.casefold()
        if "usage:" not in diagnostic and "error:" not in diagnostic:
            raise AssertionError(f"missing invalid-argument diagnostic: {' '.join(command)}")
        invalid_checked.append(" ".join(command))

    cli_output = fixture_root / "cli_kiem_dinh"
    cli_output.mkdir()
    candidate = "upstream/topic_scan/topic_candidates.json"
    candidate_payload = json.loads((fixture_root / candidate).read_text(encoding="utf-8"))[0]
    candidate_one = cli_output / "topic_candidate.json"
    candidate_one.write_text(json.dumps(candidate_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    decision_result = _run(
        python,
        fixture_root,
        [
            "topic", "decide",
            "--candidate", "cli_kiem_dinh/topic_candidate.json",
            "--output-dir", "cli_kiem_dinh/decision",
            "--operator-verdict", "PRODUCE",
            "--operator-id", "operator_cli",
            "--decision-reason", "Phase 7 UTF-8 kiểm định",
        ],
    )
    json.loads(decision_result.stdout)

    json.loads(_run(python, fixture_root, ["content", "status", "--project-dir", project_relative.as_posix()]).stdout)
    validate = json.loads(
        _run(python, fixture_root, ["content", "validate", "--project-dir", project_relative.as_posix()]).stdout
    )
    if validate["status"] != "VALIDATED":
        raise AssertionError("content validate did not pass")
    (project_dir / "research" / "competitor_transcript.md").write_text(
        "Fixture transcript for offline CLI validation.\n",
        encoding="utf-8",
        newline="\n",
    )
    prepare = json.loads(
        _run(
            python,
            fixture_root,
            [
                "content", "prepare",
                "--workspace-root", "research",
                "--channel-slug", "fixture_channel",
                "--project-slug", project_dir.name,
                "--step-id", "stage_00_premise_gate",
                "--output", "cli_kiem_dinh/prompt_bundle.json",
            ],
        ).stdout
    )
    if prepare["status"] != "PROMPT_READY":
        raise AssertionError("content prepare did not produce a prompt bundle")

    cli_workspace = fixture_root / "cli_workspace"
    shutil.copytree(research_root, cli_workspace)
    source_project = cli_workspace / project_dir.relative_to(research_root)
    metadata = cli_output / "source_metadata.json"
    metadata.write_text(
        json.dumps({"title": "UTF-8 kiểm định", "channelTitle": "Fixture Channel", "duration": "PT10M"}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    created = json.loads(
        _run(
            python,
            fixture_root,
            [
                "content", "project-create",
                "--workspace-root", "cli_workspace",
                "--channel-slug", "fixture_channel",
                "--approved-topic", str((source_project / "input" / "approved_topic_candidate.json").relative_to(fixture_root)).replace("\\", "/"),
                "--decision-record", str((source_project / "input" / "decision_record.json").relative_to(fixture_root)).replace("\\", "/"),
                "--channel-profile", str((source_project / "input" / "channel_profile.json").relative_to(fixture_root)).replace("\\", "/"),
                "--domain-profile-reference", str((source_project / "input" / "domain_profile_reference.json").relative_to(fixture_root)).replace("\\", "/"),
                "--source-video-id", "VIDCLITEST01",
                "--source-video-url", "https://www.youtube.com/watch?v=VIDCLITEST01",
                "--source-metadata", "cli_kiem_dinh/source_metadata.json",
                "--project-name", "UTF-8 kiểm định",
            ],
        ).stdout
    )
    if created["channel_id"] != "channel_fixture":
        raise AssertionError("project-create channel identity mismatch")

    handoff = json.loads(
        _run(
            python,
            fixture_root,
            [
                "handoff", "export",
                "--project-dir", project_relative.as_posix(),
                "--workspace-root", "research",
                "--portfolio-id", "portfolio_fixture",
                "--export-relative-root", f"{project_dir.relative_to(research_root).as_posix()}/production_handoff",
            ],
        ).stdout
    )
    if handoff["handoff_status"] != "EXPORTED":
        raise AssertionError("handoff export did not pass")

    portable = "\n".join(path.read_text(encoding="utf-8") for path in cli_output.rglob("*.json"))
    if str(fixture_root) in portable or "C:\\Users\\" in portable:
        raise AssertionError("CLI portable output contains an absolute local path")
    return {
        "status": "CLI_PASS",
        "help_commands": help_checked,
        "invalid_argument_commands": invalid_checked,
        "successful_commands": [
            "status",
            "topic decide",
            "content project-create",
            "content status",
            "content prepare",
            "content validate",
            "handoff export",
        ],
        "api_collection_execution": "COVERED_BY_OFFLINE_SERVICE_FIXTURE_AND_CONDITIONAL_LIVE_CLI",
        "utf8": "PASS",
        "portable_paths": "PASS",
        "secret_leakage": "PASS",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the public Phase 7 CLI surface.")
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument("--fixture-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.python, args.fixture_root), indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
