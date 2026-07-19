from __future__ import annotations

import json
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .content_development.narration.service import write_narration
from .content_development.package.service import create_package
from .content_development.projects.service import create_project, transition_project
from .content_development.red_team.service import run_red_team
from .content_development.research.evidence_ledger import write_evidence_ledger
from .content_development.research.research_pack import write_research_pack
from .content_development.retention.service import write_retention_outline
from .content_development.service import finalize_content
from .content_development.workspace.service import create_channel
from .production_handoff.service import export_handoff
from .production_package.format_contract import select_content_format
from .shared.schemas.registry import SchemaRegistry
from .shared.storage.atomic import atomic_write_json
from .shared.time.utc import UtcClock
from .topic_decision.service import decide_topic


FIXED_CLOCK = UtcClock(lambda: datetime(2026, 7, 17, 12, 0, 0, tzinfo=timezone.utc))


def _repository_root() -> Path:
    for candidate in (Path(__file__).resolve(), *Path(__file__).resolve().parents, Path(sys.prefix)):
        if (candidate / "examples/valid/topic_candidate.json").exists():
            return candidate
    raise FileNotFoundError("repository examples unavailable")


def _fixtures(channel_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    root = _repository_root()
    topic = json.loads((root / "examples/valid/topic_candidate.json").read_text(encoding="utf-8"))
    channel = json.loads((root / "examples/valid/channel_profile.json").read_text(encoding="utf-8"))
    topic["channel_id"] = channel_id
    channel["channel_id"] = channel_id
    domain = {
        "schema_name": "domain_profile_reference",
        "schema_version": "1.0.0",
        "created_at": FIXED_CLOCK.now_iso(),
        "domain_profile_id": "history_general",
        "domain_profile_version": "1.0.0",
        "domain_type": "history",
        "profile_location": "domain_profiles/history_general/domain_profile.json",
        "required_research_artifacts": ["research_pack", "evidence_ledger"],
        "claim_status_vocabulary": ["VERIFIED", "ATTRIBUTED", "DISPUTED", "UNSUPPORTED", "FALSE"],
    }
    return topic, channel, domain


def run_offline_flow(
    output_root: Path | str,
    *,
    operator_verdict: str = "PRODUCE",
    channel_slug: str = "fixture_channel",
    channel_id: str = "channel_fixture",
    youtube_channel_id: str = "UCFIXTURE0001",
    topic_candidate: dict[str, Any] | None = None,
    upstream_references: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root = Path(output_root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    fixture_dir = root / "fixture_inputs"
    fixture_dir.mkdir()
    topic, channel, domain = _fixtures(channel_id)
    if topic_candidate is not None:
        topic = deepcopy(topic_candidate)
        topic["channel_id"] = channel_id
    references = upstream_references or {}
    market_fixture = references.get("market_discovery") or {
        "fixture": True,
        "topic_candidate_id": topic["topic_candidate_id"],
        "source": "offline_market_discovery",
    }
    competitor_fixture = references.get("competitor_research") or {
        "fixture": True,
        "competitor_id": "competitor_fixture",
        "video_id": "video_fixture_001",
        "source": "offline_competitor_research",
    }
    atomic_write_json(fixture_dir / "market_discovery_fixture.json", market_fixture)
    atomic_write_json(fixture_dir / "competitor_research_fixture.json", competitor_fixture)

    if operator_verdict == "PRODUCE" and isinstance(topic.get("extensions"), dict) and "long_form_feasibility" in topic["extensions"]:
        topic["extensions"]["requested_format"] = "SHORT_FORM"

    decision = decide_topic(
        topic,
        output_dir=root / "topic_decision",
        operator_verdict=operator_verdict,
        operator_id="fixture_operator",
        decision_reason=f"Synthetic offline {operator_verdict} fixture",
        competitor_references=["competitor_reference_001"],
        clock=FIXED_CLOCK,
    )
    if operator_verdict != "PRODUCE":
        return {
            "status": f"{operator_verdict}_STOPPED",
            "fixture": True,
            "content_project_created": False,
            "handoff_exported": False,
        }

    create_channel(
        root,
        channel_slug=channel_slug,
        display_name="Fixture Channel",
        youtube_channel_id=youtube_channel_id,
        youtube_handle="@fixture",
    )
    manifest = create_project(
        root,
        channel_slug=channel_slug,
        approved_topic=decision.approved_topic_candidate,
        decision_record=decision.decision_record,
        channel_profile=channel,
        domain_profile_reference=domain,
        source_video_id=competitor_fixture["video_id"],
        source_video_url="https://www.youtube.com/watch?v=video_fixture_001",
        source_metadata={"title": "Synthetic fixture competitor", "channelTitle": "Fixture Competitor", "duration": "PT10M"},
        project_name="offline fixture",
        created_at="2026-07-17T12:00:00+00:00",
        clock=FIXED_CLOCK,
    )
    project_dir = root / manifest["workspace_location"]
    select_content_format(project_dir, profile="SHORT_FORM")
    transition_project(project_dir, "RESEARCHING", clock=FIXED_CLOCK)
    write_research_pack(
        project_dir,
        "# Research Pack\n\nSynthetic fixture evidence for offline validation only.\n",
        source_references=["source_fixture_001"],
        clock=FIXED_CLOCK,
    )
    write_evidence_ledger(
        project_dir,
        [{
            "evidence_entry_id": "evidence_fixture_001",
            "claim_text": "Harbor logistics shaped imperial power.",
            "claim_status": "VERIFIED",
            "claim_status_profile": "history_v1",
            "source_references": [{
                "reference_id": "source_fixture_001",
                "reference_type": "fixture",
                "location": "fixture_inputs/competitor_research_fixture.json",
            }],
            "allowed_wording": "Harbor logistics shaped imperial power.",
            "prohibited_wording": ["invented false claim"],
        }],
        clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        project_dir,
        package_version="1.0.0",
        primary_title="The Harbor Machine That Moved an Empire",
        thumbnail_concept="Ancient crane lifting cargo over a crowded harbor. Overlay: HARBOR?",
        package_promise="Show how harbor logistics moved an empire",
        first_15_second_proof="A crane lifts a massive cargo block",
        demand_anchor="harbor logistics",
        approval_status="APPROVED",
        operator_id="fixture_operator",
        clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    write_retention_outline(project_dir, "# Retention Outline\n\n0-5: action\n5-15: package proof\n15-30: central question\n")
    write_narration(
        project_dir,
        "Harbor logistics shaped imperial power. "
        + "Evidence supports the documented mechanism and its human consequences. " * 20
        + "A crane lifts cargo and reveals the human cost.\n",
        package=package,
    )
    run_red_team(project_dir, forbidden_claim_statuses={"FALSE"}, operator_warning_override=True)
    finalize_content(project_dir, description="Synthetic fixture description.", hashtags=["#fixture"])
    handoff = export_handoff(
        project_dir,
        workspace_root=root,
        portfolio_id="portfolio_fixture",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff",
        clock=FIXED_CLOCK,
    )
    errors = SchemaRegistry.from_repository().validate("production_handoff", handoff)
    if errors:
        raise ValueError("; ".join(errors))
    return {
        "status": "OFFLINE_PASS",
        "fixture": True,
        "content_project_created": True,
        "handoff_exported": True,
        "project_location": manifest["workspace_location"],
        "handoff_location": f"{manifest['workspace_location']}/production_handoff/v1",
        "handoff": handoff,
    }
