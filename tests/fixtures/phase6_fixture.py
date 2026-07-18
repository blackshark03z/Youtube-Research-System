from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research_system.content_development.narration.service import write_narration
from research_system.content_development.package.service import create_package
from research_system.content_development.projects.service import create_project, transition_project
from research_system.content_development.red_team.service import run_red_team
from research_system.content_development.research.evidence_ledger import write_evidence_ledger
from research_system.content_development.research.research_pack import write_research_pack
from research_system.content_development.retention.service import write_retention_outline
from research_system.content_development.service import finalize_content
from research_system.content_development.workspace.service import create_channel
from research_system.shared.time.utc import UtcClock
from research_system.topic_decision.service import decide_topic
from research_system.production_package.format_contract import select_content_format


ROOT = Path(__file__).resolve().parents[2]
FIXED_CLOCK = UtcClock(lambda: datetime(2026, 7, 17, 12, 0, 0, tzinfo=timezone.utc))


def topic_candidate(channel_id: str = "channel_alpha", topic_id: str = "topic_candidate_001") -> dict[str, Any]:
    value = json.loads((ROOT / "examples" / "valid" / "topic_candidate.json").read_text(encoding="utf-8"))
    value["channel_id"] = channel_id
    value["topic_candidate_id"] = topic_id
    return value


def channel_profile(channel_id: str = "channel_alpha", name: str = "Channel Alpha") -> dict[str, Any]:
    value = json.loads((ROOT / "examples" / "valid" / "channel_profile.json").read_text(encoding="utf-8"))
    value["channel_id"] = channel_id
    value["channel_name"] = name
    return value


def domain_profile() -> dict[str, Any]:
    return {
        "schema_name": "domain_profile_reference",
        "schema_version": "1.0.0",
        "created_at": "2026-07-17T12:00:00Z",
        "domain_profile_id": "history_general",
        "domain_profile_version": "1.0.0",
        "domain_type": "history",
        "profile_location": "domain_profiles/history_general/domain_profile.json",
        "required_research_artifacts": ["research_pack", "evidence_ledger"],
        "claim_status_vocabulary": ["VERIFIED", "ATTRIBUTED", "DISPUTED", "UNSUPPORTED", "FALSE"],
    }


def setup_channel(root: Path, slug: str = "channel_alpha", channel_id: str = "channel_alpha", youtube_id: str = "UCALPHA001") -> None:
    create_channel(
        root,
        channel_slug=slug,
        display_name="Kênh Lịch Sử",
        youtube_channel_id=youtube_id,
        youtube_handle=f"@{slug}",
    )


def produce_decision(root: Path, *, channel_id: str = "channel_alpha", topic_id: str = "topic_candidate_001"):
    return decide_topic(
        topic_candidate(channel_id, topic_id),
        output_dir=root / "decisions" / topic_id,
        operator_verdict="PRODUCE",
        operator_id="operator_primary",
        decision_reason="Approved fixture",
        competitor_references=["competitor_reference_001"],
        clock=FIXED_CLOCK,
    )


def create_fixture_project(
    root: Path,
    *,
    slug: str = "channel_alpha",
    channel_id: str = "channel_alpha",
    youtube_id: str = "UCALPHA001",
    topic_id: str = "topic_candidate_001",
    video_id: str = "video_fixture_001",
) -> tuple[Path, dict[str, Any]]:
    setup_channel(root, slug, channel_id, youtube_id)
    decision = produce_decision(root, channel_id=channel_id, topic_id=topic_id)
    manifest = create_project(
        root,
        channel_slug=slug,
        approved_topic=decision.approved_topic_candidate,
        decision_record=decision.decision_record,
        channel_profile=channel_profile(channel_id),
        domain_profile_reference=domain_profile(),
        source_video_id=video_id,
        source_video_url=f"https://www.youtube.com/watch?v={video_id}",
        source_metadata={"title": "Fixture competitor", "channelTitle": "Competitor", "duration": "PT10M"},
        project_name="harbor machine",
        created_at="2026-07-17T12:00:00+00:00",
        clock=FIXED_CLOCK,
    )
    project_dir = root / manifest["workspace_location"]
    select_content_format(project_dir, profile="SHORT_FORM")
    return project_dir, manifest


def evidence_entry(project_id: str, status: str = "VERIFIED", *, sources: bool = True) -> dict[str, Any]:
    return {
        "evidence_entry_id": f"evidence_{status.lower()}",
        "claim_text": "Harbor logistics shaped imperial power.",
        "claim_status": status,
        "claim_status_profile": "history_v1",
        "content_project_id": project_id,
        "source_references": (
            [{"reference_id": "source_001", "reference_type": "book", "location": "sources/source_001.md"}]
            if sources else []
        ),
        "allowed_wording": "Harbor logistics shaped imperial power.",
        "prohibited_wording": ["invented false claim"],
    }


def build_ready_project(root: Path) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    project_dir, manifest = create_fixture_project(root)
    transition_project(project_dir, "RESEARCHING", clock=FIXED_CLOCK)
    write_research_pack(project_dir, "# Research Pack\n\nVerified logistics evidence.\n", source_references=["source_001"], clock=FIXED_CLOCK)
    write_evidence_ledger(project_dir, [evidence_entry(manifest["content_project_id"])], clock=FIXED_CLOCK)
    transition_project(project_dir, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        project_dir,
        package_version="1.0.0",
        primary_title="The Harbor Machine That Moved an Empire",
        thumbnail_concept="Ancient crane over a crowded harbor. Overlay: HARBOR?",
        package_promise="Show how harbor logistics moved an empire",
        first_15_second_proof="A crane lifts a massive cargo block",
        demand_anchor="harbor logistics",
        approval_status="APPROVED",
        operator_id="operator_primary",
        clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    write_retention_outline(project_dir, "# Retention Outline\n\n0-5 action\n5-15 proof\n15-30 question\n")
    write_narration(
        project_dir,
        "Harbor logistics shaped imperial power. "
        + "Evidence supports the documented mechanism and its human consequences. " * 20
        + "A crane lifts cargo and reveals the human cost.\n",
        package=package,
    )
    assert run_red_team(project_dir, forbidden_claim_statuses={"FALSE"}, operator_warning_override=True)["status"] == "PASS"
    finalize_content(project_dir, description="Fixture description.", hashtags=["#history"])
    return project_dir, manifest, package
