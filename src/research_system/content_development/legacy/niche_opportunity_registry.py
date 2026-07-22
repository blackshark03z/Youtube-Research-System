from __future__ import annotations

import json
from pathlib import Path
from typing import Any


NOT_CONFIGURED = "NOT_CONFIGURED"
NOT_AVAILABLE = "NOT_AVAILABLE"
NOT_PROVEN = "NOT_PROVEN"

MARKET_SOURCE = "market_candidates.json"
TOPIC_SOURCE = "topic_candidates.json"


def _safe_diagnostic(code: str, message: str, source_ref: str | None = None) -> dict[str, str]:
    diagnostic = {"code": code, "message": message}
    if source_ref:
        diagnostic["source_ref"] = source_ref
    return diagnostic


def _relative_to_root(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return NOT_AVAILABLE


def _read_json_array(root: Path, path: Path) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
    source_ref = _relative_to_root(root, path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], _safe_diagnostic("EVIDENCE_MALFORMED", "Evidence JSON could not be parsed.", source_ref)
    if not isinstance(payload, list):
        return [], _safe_diagnostic("EVIDENCE_MALFORMED", "Evidence source must contain a JSON array.", source_ref)
    records: list[dict[str, Any]] = []
    for index, item in enumerate(payload):
        if isinstance(item, dict):
            records.append(item)
        else:
            return [], _safe_diagnostic("EVIDENCE_MALFORMED", f"Evidence item #{index + 1} is not an object.", source_ref)
    return records, None


def _source_paths(root: Path, filename: str) -> list[Path]:
    ignored_parts = {".git", ".pytest_cache", "__pycache__", ".venv", "build"}
    output: list[Path] = []
    for path in root.rglob(filename):
        if any(part in ignored_parts for part in path.relative_to(root).parts):
            continue
        output.append(path)
    return sorted(output)


def _manifest_for(path: Path) -> dict[str, Any] | None:
    manifest = path.parent / "research_run_manifest.json"
    if not manifest.exists():
        return None
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


def _identity_status(value: Any) -> str:
    return "PRESENT" if isinstance(value, str) and value.strip() else "MISSING"


def _metric_summary(metrics: Any) -> dict[str, Any]:
    if not isinstance(metrics, dict) or not metrics:
        return {"status": NOT_AVAILABLE, "metrics": {}}
    return {"status": "AVAILABLE", "metrics": metrics}


def _validation_state(record: dict[str, Any], manifest: dict[str, Any] | None) -> str:
    if record.get("operator_verdict") in {"SHORTLIST", "HOLD", "REJECT"}:
        return str(record["operator_verdict"])
    if record.get("status"):
        return str(record["status"])
    if record.get("candidate_status"):
        return str(record["candidate_status"])
    if manifest and manifest.get("run_status"):
        return str(manifest["run_status"])
    return NOT_PROVEN


def _topic_link_count(market: dict[str, Any], topics: list[dict[str, Any]]) -> int:
    market_id = market.get("market_id")
    run_id = market.get("research_run_id")
    return sum(
        1
        for topic in topics
        if (market_id and topic.get("market_id") == market_id)
        or (run_id and topic.get("research_run_id") == run_id)
    )


def _policy_notes() -> list[dict[str, str]]:
    return [
        {
            "label": "Premise Gate",
            "metadata_class": "WORKFLOW_POLICY",
            "source": "workflows/mist_of_ages_assisted_content/v3/contracts/premise_gate_contract.json",
        },
        {
            "label": "Demand Anchor",
            "metadata_class": "WORKFLOW_POLICY",
            "source": "workflows/mist_of_ages_assisted_content/v3/prompts/stage_00_premise_gate.md",
        },
        {
            "label": "First-30-second complexity budget",
            "metadata_class": "WORKFLOW_POLICY",
            "source": "workflows/mist_of_ages_assisted_content/v3/prompts/prompt_03_creative_strategist.md",
        },
        {
            "label": "Historical evidence rules",
            "metadata_class": "CHANNEL_POLICY",
            "source": "workflows/mist_of_ages_assisted_content/v3/prompts/prompt_02_historical_researcher.md",
        },
        {
            "label": "Package and thumbnail readability checks",
            "metadata_class": "WORKFLOW_POLICY",
            "source": "workflows/mist_of_ages_assisted_content/v3/contracts/package_appeal_contract.json",
        },
        {
            "label": "Stick-figure production fit assumptions",
            "metadata_class": "CHANNEL_POLICY",
            "source": "channels/mist_of_ages/channel.json",
        },
    ]


def _market_record(
    root: Path,
    source: Path,
    record: dict[str, Any],
    topics: list[dict[str, Any]],
    manifest: dict[str, Any] | None,
) -> dict[str, Any]:
    identity = record.get("market_candidate_id")
    source_ref = _relative_to_root(root, source)
    created = record.get("created_at") or NOT_AVAILABLE
    updated = record.get("updated_at") or created
    diagnostics = []
    if _identity_status(identity) == "MISSING":
        diagnostics.append(_safe_diagnostic("OPPORTUNITY_IDENTITY_MISSING", "market_candidate_id is not present.", source_ref))
    return {
        "safe_read_key": identity if _identity_status(identity) == "PRESENT" else None,
        "source_ref": source_ref,
        "source_type": "MARKET_CANDIDATE",
        "source_classification": "CANONICAL_STRUCTURED_SOURCE",
        "identity_status": _identity_status(identity),
        "opportunity_id": identity if _identity_status(identity) == "PRESENT" else None,
        "channel_id": record.get("channel_id") or (manifest or {}).get("channel_id") or NOT_CONFIGURED,
        "label": record.get("label") or NOT_AVAILABLE,
        "summary": record.get("analyst_notes") or NOT_AVAILABLE,
        "opportunity_level": "NICHE_LEVEL",
        "status": record.get("status") or NOT_PROVEN,
        "created_at": created,
        "updated_at": updated,
        "audience_or_market": {
            "target_language": record.get("target_language") or NOT_AVAILABLE,
            "target_country": record.get("target_country") or NOT_AVAILABLE,
            "seed_queries": record.get("seed_queries") if isinstance(record.get("seed_queries"), list) else [],
        },
        "demand_evidence_summary": {
            "status": "AVAILABLE" if record.get("public_demand_evidence") else NOT_AVAILABLE,
            "references": record.get("public_demand_evidence") if isinstance(record.get("public_demand_evidence"), list) else [],
        },
        "competition_evidence_summary": _metric_summary(record.get("observed_metrics")),
        "trend_freshness_evidence": _metric_summary(record.get("derived_metrics")),
        "competitor_count": (record.get("observed_metrics") or {}).get("channel_count", NOT_AVAILABLE)
        if isinstance(record.get("observed_metrics"), dict)
        else NOT_AVAILABLE,
        "evidence_artifact_count": len(record.get("public_demand_evidence") or []),
        "production_fit_notes": NOT_PROVEN,
        "channel_workflow_policy_notes": _policy_notes(),
        "linked_topic_candidate_count": _topic_link_count(record, topics),
        "validation_state": _validation_state(record, manifest),
        "diagnostics": diagnostics,
    }


def _topic_record(root: Path, source: Path, record: dict[str, Any], manifest: dict[str, Any] | None) -> dict[str, Any]:
    identity = record.get("topic_candidate_id")
    source_ref = _relative_to_root(root, source)
    diagnostics = []
    if _identity_status(identity) == "MISSING":
        diagnostics.append(_safe_diagnostic("TOPIC_IDENTITY_MISSING", "topic_candidate_id is not present.", source_ref))
    observed = record.get("observed_evidence") if isinstance(record.get("observed_evidence"), dict) else {}
    return {
        "safe_read_key": identity if _identity_status(identity) == "PRESENT" else None,
        "source_ref": source_ref,
        "source_type": "TOPIC_CANDIDATE",
        "source_classification": "TOPIC_LEVEL_NOT_NICHE_LEVEL",
        "identity_status": _identity_status(identity),
        "opportunity_id": None,
        "topic_candidate_id": identity if _identity_status(identity) == "PRESENT" else None,
        "channel_id": record.get("channel_id") or (manifest or {}).get("channel_id") or NOT_CONFIGURED,
        "label": record.get("topic_label") or NOT_AVAILABLE,
        "summary": record.get("one_sentence_premise") or record.get("evidence_summary") or NOT_AVAILABLE,
        "opportunity_level": "TOPIC_LEVEL",
        "status": record.get("candidate_status") or NOT_PROVEN,
        "created_at": record.get("created_at") or NOT_AVAILABLE,
        "updated_at": record.get("updated_at") or record.get("created_at") or NOT_AVAILABLE,
        "audience_or_market": {"domain_profile": record.get("domain_profile") or NOT_CONFIGURED},
        "demand_evidence_summary": {
            "status": "AVAILABLE" if record.get("demand_anchor") or record.get("evidence_summary") else NOT_AVAILABLE,
            "demand_anchor": record.get("demand_anchor") or NOT_AVAILABLE,
            "summary": record.get("evidence_summary") or NOT_AVAILABLE,
        },
        "competition_evidence_summary": _metric_summary(observed.get("public_demand_metrics")),
        "trend_freshness_evidence": {"status": NOT_PROVEN, "metrics": {}},
        "competitor_count": len(observed.get("supporting_channels") or []),
        "evidence_artifact_count": len(observed.get("supporting_video_candidates") or []),
        "production_fit_notes": record.get("extensions", {}).get("long_form_feasibility", NOT_PROVEN)
        if isinstance(record.get("extensions"), dict)
        else NOT_PROVEN,
        "channel_workflow_policy_notes": _policy_notes(),
        "linked_topic_candidate_count": NOT_AVAILABLE,
        "validation_state": _validation_state(record, manifest),
        "diagnostics": diagnostics,
    }


def _matches_filters(record: dict[str, Any], filters: dict[str, str | None]) -> bool:
    for key in ("channel_id", "opportunity_level", "source_type", "validation_state"):
        value = filters.get(key)
        if value and str(record.get(key)) != value:
            return False
    return True


def build_niche_opportunity_registry_view(
    root: Path | str,
    *,
    safe_read_key: str | None = None,
    channel_id: str | None = None,
    opportunity_level: str | None = None,
    source_type: str | None = None,
    validation_state: str | None = None,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    diagnostics: list[dict[str, str]] = []
    topic_sources = _source_paths(resolved_root, TOPIC_SOURCE)
    topics_by_source: dict[Path, list[dict[str, Any]]] = {}
    all_topics: list[dict[str, Any]] = []
    for path in topic_sources:
        records, diagnostic = _read_json_array(resolved_root, path)
        if diagnostic:
            diagnostics.append(diagnostic)
            continue
        topics_by_source[path] = records
        all_topics.extend(records)

    records: list[dict[str, Any]] = []
    for path in _source_paths(resolved_root, MARKET_SOURCE):
        source_records, diagnostic = _read_json_array(resolved_root, path)
        if diagnostic:
            diagnostics.append(diagnostic)
            continue
        manifest = _manifest_for(path)
        for item in source_records:
            records.append(_market_record(resolved_root, path, item, all_topics, manifest))

    for path, source_records in topics_by_source.items():
        manifest = _manifest_for(path)
        for item in source_records:
            records.append(_topic_record(resolved_root, path, item, manifest))

    filters = {
        "channel_id": channel_id,
        "opportunity_level": opportunity_level,
        "source_type": source_type,
        "validation_state": validation_state,
    }
    filtered = [record for record in records if _matches_filters(record, filters)]
    if safe_read_key:
        filtered = [record for record in filtered if record.get("safe_read_key") == safe_read_key]
        if not filtered:
            return {
                "read_only": True,
                "write_actions": [],
                "registry_location": "market_candidates.json; topic_candidates.json",
                "status": "UNAVAILABLE",
                "diagnostic": _safe_diagnostic("NICHE_OPPORTUNITY_NOT_FOUND", "The requested read key is not available."),
                "records": [],
                "policy_context": _policy_notes(),
            }

    status = "AVAILABLE" if filtered else "UNAVAILABLE"
    if diagnostics:
        status = "INVALID" if not filtered else "PARTIAL"

    return {
        "read_only": True,
        "write_actions": [],
        "registry_location": "market_candidates.json; topic_candidates.json",
        "status": status,
        "diagnostic": diagnostics[0] if diagnostics and not filtered else None,
        "diagnostics": diagnostics,
        "filters": {key: value for key, value in filters.items() if value},
        "records": filtered,
        "policy_context": _policy_notes(),
        "source_contract": {
            "opportunity_source": "src/research_system/discovery/market_scan/service.py::write_canonical_outputs -> market_candidates.json",
            "competitor_evidence_source": "src/research_system/discovery/market_scan/service.py::_channel_summary -> channel_candidates.json and observed_metrics.channel_count",
            "topic_candidate_source": "src/research_system/discovery/topic_scan/service.py::write_canonical_outputs -> topic_candidates.json",
            "channel_binding_source": "channels/*/channel.json when present; market/topic channel_id otherwise",
            "stable_opportunity_identity": "YES when market_candidate_id or topic_candidate_id is present; MISSING otherwise",
        },
    }
