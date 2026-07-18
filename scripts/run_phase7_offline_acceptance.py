from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if importlib.util.find_spec("research_system") is None:
    sys.path.insert(0, str(ROOT / "src"))

from research_system.competitor_research.dataset import ChannelRequest, DatasetOptions, run_dataset_build
from research_system.competitor_research.video_probe import VideoProbeOptions, run_video_probe
from research_system.discovery.market_scan import MarketScanOptions, QuerySpec, run_market_scan
from research_system.discovery.topic_scan import TopicScanOptions, run_topic_scan
from research_system.offline_flow import run_offline_flow
from research_system.production_handoff.service import export_handoff
from research_system.shared.schemas.registry import SchemaRegistry
from research_system.shared.storage.atomic import atomic_write_json, read_json


ANCHOR = datetime(2026, 7, 17, 12, 0, 0, tzinfo=timezone.utc)
CHANNEL_ID = "UCCHANNEL01"
TARGET_ID = "VIDTARGET01"
RECENT_IDS = ("VIDRECENT01", "VIDRECENT02")
SHORT_ID = "SHORTVIDEO1"
PLAYLIST_ID = "UUCHANNEL01"


def _video(video_id: str, title: str, published: str, duration: str, views: int) -> dict[str, Any]:
    return {
        "id": video_id,
        "snippet": {
            "title": title,
            "channelId": CHANNEL_ID,
            "channelTitle": "Fixture Channel",
            "publishedAt": published,
        },
        "contentDetails": {"duration": duration},
        "statistics": {
            "viewCount": str(views),
            "likeCount": str(views // 20),
            "commentCount": str(views // 100),
        },
    }


VIDEOS = {
    TARGET_ID: _video(TARGET_ID, "Target Opportunity", "2026-07-10T12:00:00Z", "PT12M", 3000),
    RECENT_IDS[0]: _video(RECENT_IDS[0], "Recent One", "2026-07-15T12:00:00Z", "PT10M", 1000),
    RECENT_IDS[1]: _video(RECENT_IDS[1], "Recent Two", "2026-07-12T12:00:00Z", "PT14M", 2000),
    SHORT_ID: _video(SHORT_ID, "Short Clip", "2026-07-16T12:00:00Z", "PT1M", 9000),
}
CHANNEL = {
    "id": CHANNEL_ID,
    "snippet": {"title": "Fixture Channel", "publishedAt": "2020-01-01T00:00:00Z"},
    "contentDetails": {"relatedPlaylists": {"uploads": PLAYLIST_ID}},
    "statistics": {
        "subscriberCount": "10000",
        "viewCount": "500000",
        "videoCount": "100",
        "hiddenSubscriberCount": False,
    },
}


class FixtureClient:
    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        if resource == "search":
            return {
                "items": [
                    {"id": {"videoId": TARGET_ID}, "snippet": VIDEOS[TARGET_ID]["snippet"]},
                    {"id": {"videoId": SHORT_ID}, "snippet": VIDEOS[SHORT_ID]["snippet"]},
                ]
            }
        if resource == "videos":
            ids = str(params.get("id", "")).split(",")
            return {"items": [VIDEOS[item_id] for item_id in ids if item_id in VIDEOS]}
        if resource == "channels":
            return {"items": [CHANNEL]} if params.get("id") == CHANNEL_ID else {"items": []}
        if resource == "playlistItems":
            ids = [TARGET_ID, *RECENT_IDS, SHORT_ID]
            return {
                "items": [
                    {"contentDetails": {"videoId": item_id}, "snippet": {"resourceId": {"videoId": item_id}}}
                    for item_id in ids
                ]
            }
        raise AssertionError(f"unexpected fixture resource: {resource}")


def _validate_json_artifacts(root: Path, registry: SchemaRegistry) -> int:
    validated = 0
    for path in root.rglob("*.json"):
        # Workflow control records have their own domain validators and are not
        # entries in the frozen shared schema catalog.
        if "workflow" in path.parts or "workflows" in path.parts:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        records = payload if isinstance(payload, list) else [payload]
        for record in records:
            if not isinstance(record, dict) or not record.get("schema_name"):
                continue
            errors = registry.validate(record["schema_name"], record, str(record.get("schema_version", "1.0.0")))
            if errors:
                raise ValueError(f"{path}: {'; '.join(errors)}")
            validated += 1
    return validated


def _assert_blocked_copy(source_root: Path, target_root: Path, project_location: str, scenario: str) -> None:
    shutil.copytree(source_root, target_root)
    project_dir = target_root / project_location
    if scenario == "package_mismatch":
        identity_path = project_dir / "final_output_identity.json"
        identity = read_json(identity_path)
        identity["package_id"] = "package:mismatch"
        atomic_write_json(identity_path, identity, fsync=True)
    elif scenario == "checksum_failure":
        content_path = project_dir / "content.md"
        content_path.write_text(content_path.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8", newline="\n")
    elif scenario == "blocked_evidence":
        ledger_path = project_dir / "workflow" / "evidence_ledger.json"
        ledger = read_json(ledger_path)
        ledger[0]["claim_status"] = "FALSE"
        atomic_write_json(ledger_path, ledger, fsync=True)
        atomic_write_json(
            project_dir / "workflow" / "red_team_report.json",
            {
                "status": "BLOCKED",
                "blocking_findings": [{"code": "FORBIDDEN_CLAIM", "message": ledger[0]["evidence_entry_id"]}],
                "warnings": [],
            },
            fsync=True,
        )
    else:
        raise ValueError(f"unknown scenario: {scenario}")
    handoff = export_handoff(
        project_dir,
        workspace_root=target_root,
        portfolio_id="portfolio_fixture",
        export_relative_root=f"{project_location}/production_handoff",
    )
    if handoff["handoff_status"] != "BLOCKED":
        raise AssertionError(f"{scenario} did not block")
    if (project_dir / "production_handoff" / "v2").exists():
        raise AssertionError(f"{scenario} created a blocked export directory")


def run(output_root: Path) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=False)
    client = FixtureClient()
    upstream = output_root / "upstream"
    topic_dir = upstream / "topic_scan"
    market_dir = upstream / "market_scan"
    dataset_dir = upstream / "competitor_dataset"
    probe_dir = upstream / "video_probe"

    run_topic_scan(client, TopicScanOptions(("fixture topic",)), topic_dir, anchor=ANCHOR)
    run_market_scan(
        client,
        MarketScanOptions(
            queries=(QuerySpec("fixture", "fixture query"),),
            published_after="2026-01-01T00:00:00Z",
            published_before="2026-07-17T12:00:00Z",
            channel_history_uploads=4,
            min_duration_seconds=240,
        ),
        market_dir,
        anchor=ANCHOR,
    )
    run_dataset_build(
        client,
        DatasetOptions(
            channels=(ChannelRequest(f"https://youtube.com/channel/{CHANNEL_ID}"),),
            videos_per_channel=3,
            max_uploads_scanned_per_channel=10,
            min_duration_seconds=240,
            download_transcripts=False,
        ),
        dataset_dir,
        anchor=ANCHOR,
    )
    run_video_probe(client, VideoProbeOptions(video_id=TARGET_ID), probe_dir, anchor=ANCHOR)

    topic_candidate = read_json(topic_dir / "topic_candidates.json")[0]
    references = {
        "market_discovery": {
            "fixture": True,
            "topic_candidate_id": topic_candidate["topic_candidate_id"],
            "research_run_manifest": "upstream/market_scan/research_run_manifest.json",
        },
        "competitor_research": {
            "fixture": True,
            "competitor_id": "competitor_fixture",
            "video_id": TARGET_ID,
            "dataset_manifest": "upstream/competitor_dataset/competitor_dataset_manifest.json",
            "video_probe": "upstream/video_probe/video_probe.json",
        },
    }
    content_root = output_root / "research"
    produced = run_offline_flow(
        content_root,
        topic_candidate=topic_candidate,
        upstream_references=references,
    )
    hold = run_offline_flow(output_root / "hold", operator_verdict="HOLD", topic_candidate=topic_candidate)
    reject = run_offline_flow(output_root / "reject", operator_verdict="REJECT", topic_candidate=topic_candidate)
    if hold["content_project_created"] or reject["content_project_created"]:
        raise AssertionError("HOLD/REJECT created a content project")

    for scenario in ("blocked_evidence", "package_mismatch", "checksum_failure"):
        _assert_blocked_copy(
            content_root,
            output_root / "negative" / scenario,
            produced["project_location"],
            scenario,
        )

    channel_a = run_offline_flow(
        output_root / "channels" / "a",
        channel_slug="channel_a",
        channel_id="channel_a",
        youtube_channel_id="UCCHANNELA01",
        topic_candidate=topic_candidate,
        upstream_references=references,
    )
    channel_b = run_offline_flow(
        output_root / "channels" / "b",
        channel_slug="channel_b",
        channel_id="channel_b",
        youtube_channel_id="UCCHANNELB02",
        topic_candidate=topic_candidate,
        upstream_references=references,
    )
    if channel_a["project_location"] == channel_b["project_location"]:
        raise AssertionError("two-channel project locations collided")

    handoff_dir = content_root / produced["handoff_location"]
    final_names = sorted(path.name for path in handoff_dir.iterdir() if path.is_file())
    if final_names != ["content.md", "production_handoff.json", "publishing_package.md"]:
        raise AssertionError(f"unexpected handoff files: {final_names}")
    handoff = produced["handoff"]
    if handoff["content_project_id"] != handoff["content_file"]["content_project_id"]:
        raise AssertionError("content project identity mismatch")
    if handoff["package_id"] != handoff["publishing_package_file"]["package_id"]:
        raise AssertionError("package identity mismatch")

    validated = _validate_json_artifacts(output_root, SchemaRegistry.from_repository())
    portable_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_root.rglob("*.json")
        if "workflows" not in path.parts
    )
    if str(output_root) in portable_text or "C:\\Users\\" in portable_text:
        raise AssertionError("portable output contains an absolute local path")
    return {
        "status": "OFFLINE_PASS",
        "fixture": True,
        "modules": {
            "topic_scan": "PASS",
            "market_scan": "PASS",
            "competitor_dataset": "PASS",
            "video_probe": "PASS",
            "topic_decision": "PASS",
            "content_development": "PASS",
            "production_handoff": "PASS",
        },
        "negative_flows": {
            "hold": "PASS",
            "reject": "PASS",
            "blocked_evidence": "PASS",
            "package_mismatch": "PASS",
            "checksum_failure": "PASS",
            "two_channel_isolation": "PASS",
        },
        "validated_schema_records": validated,
        "final_output_files": final_names,
        "youtube_auto_invoked": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the deterministic Phase 7 full Research acceptance.")
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output_root), indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
