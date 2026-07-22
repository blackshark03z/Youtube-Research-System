from __future__ import annotations

import json
from pathlib import Path
from typing import Any


NOT_CONFIGURED = "NOT_CONFIGURED"
NOT_AVAILABLE = "NOT_AVAILABLE"
NOT_PROVEN = "NOT_PROVEN"

MARKET_SOURCE = "market_candidates.json"
TOPIC_SOURCE = "topic_candidates.json"
MAX_COMPARISON_CANDIDATES = 4
COMPARABILITY_STATUSES = [
    "COMPARABLE",
    "PARTIALLY_COMPARABLE",
    "NOT_COMPARABLE",
    "MISSING",
    "NOT_PROVEN",
    "DIFFERENT_UNITS",
    "POLICY_CONTEXT_ONLY",
]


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


def _raw_persisted_scores(record: dict[str, Any]) -> list[dict[str, Any]]:
    score_keys = (
        "opportunity_score",
        "outlier_score",
        "velocity_score",
        "trend_score",
        "demand_score",
        "competition_score",
    )
    scores = []
    for key in score_keys:
        if key in record:
            scores.append(
                {
                    "key": key,
                    "value": record.get(key),
                    "scale": record.get(f"{key}_scale") or NOT_PROVEN,
                    "methodology": record.get(f"{key}_methodology") or NOT_PROVEN,
                }
            )
    return scores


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
        "raw_persisted_scores": _raw_persisted_scores(record),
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
        "raw_persisted_scores": _raw_persisted_scores(record),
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


def _candidate_summary(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "safe_read_key": record.get("safe_read_key"),
        "persisted_identity": record.get("opportunity_id"),
        "label": record.get("label") or NOT_AVAILABLE,
        "channel_id": record.get("channel_id") or NOT_CONFIGURED,
        "source_ref": record.get("source_ref") or NOT_AVAILABLE,
        "identity_status": record.get("identity_status") or "MISSING",
    }


def _value_state(value: Any) -> str:
    if value is None or value == "" or value == [] or value == {}:
        return "MISSING"
    if isinstance(value, dict) and value.get("status") in {NOT_AVAILABLE, NOT_CONFIGURED}:
        return "MISSING"
    if isinstance(value, dict) and value.get("status") == NOT_PROVEN:
        return NOT_PROVEN
    if isinstance(value, str) and value in {NOT_AVAILABLE, NOT_CONFIGURED}:
        return "MISSING"
    if value == NOT_PROVEN:
        return NOT_PROVEN
    return "AVAILABLE"


def _candidate_value(record: dict[str, Any], key: str) -> Any:
    if key == "audience_or_market":
        return record.get("audience_or_market") or NOT_AVAILABLE
    if key == "demand_evidence":
        return record.get("demand_evidence_summary") or NOT_AVAILABLE
    if key == "demand_evidence_artifact_count":
        return record.get("evidence_artifact_count", NOT_AVAILABLE)
    if key == "competition_evidence":
        return record.get("competition_evidence_summary") or NOT_AVAILABLE
    if key == "competitor_count":
        return record.get("competitor_count", NOT_AVAILABLE)
    if key == "trend_freshness_evidence":
        return record.get("trend_freshness_evidence") or NOT_AVAILABLE
    if key == "production_fit":
        return record.get("production_fit_notes", NOT_PROVEN)
    if key == "raw_persisted_scores":
        return record.get("raw_persisted_scores") or []
    if key == "validation_state":
        return record.get("validation_state") or NOT_PROVEN
    if key == "channel_binding":
        return record.get("channel_id") or NOT_CONFIGURED
    if key == "linked_topic_candidate_count":
        return record.get("linked_topic_candidate_count", NOT_AVAILABLE)
    if key == "created_updated":
        return {"created_at": record.get("created_at") or NOT_AVAILABLE, "updated_at": record.get("updated_at") or NOT_AVAILABLE}
    if key == "policy_context":
        return record.get("channel_workflow_policy_notes") or []
    return NOT_AVAILABLE


def _unit_for(record: dict[str, Any], key: str) -> str:
    if key in {"demand_evidence_artifact_count", "evidence_artifact_count"}:
        return "artifacts"
    if key == "competitor_count":
        return "channels"
    if key == "linked_topic_candidate_count":
        return "topic_candidates"
    if key == "raw_persisted_scores":
        scores = record.get("raw_persisted_scores") or []
        if not scores:
            return NOT_PROVEN
        scales = sorted({str(item.get("scale") or NOT_PROVEN) for item in scores})
        return "; ".join(scales)
    value = _candidate_value(record, key)
    if isinstance(value, dict) and isinstance(value.get("metrics"), dict):
        metrics = value.get("metrics") or {}
        unit = metrics.get("unit") or metrics.get("units")
        return str(unit) if unit else NOT_PROVEN
    return NOT_AVAILABLE


def _dimension_status(key: str, values: list[dict[str, Any]]) -> str:
    if key == "policy_context":
        return "POLICY_CONTEXT_ONLY"
    states = [item["evidence_state"] for item in values]
    if all(state == "MISSING" for state in states):
        return "MISSING"
    if all(state == NOT_PROVEN for state in states):
        return NOT_PROVEN
    if any(state == "MISSING" for state in states):
        return "PARTIALLY_COMPARABLE"
    if any(state == NOT_PROVEN for state in states):
        return "PARTIALLY_COMPARABLE"
    units = [item.get("units") for item in values if item.get("units") not in {None, NOT_AVAILABLE, NOT_PROVEN}]
    if len(set(units)) > 1:
        return "DIFFERENT_UNITS"
    if key == "raw_persisted_scores" and any(item.get("units") == NOT_PROVEN for item in values):
        return NOT_PROVEN
    return "COMPARABLE"


def _dimension(
    records: list[dict[str, Any]],
    *,
    key: str,
    display_name: str,
    value_type: str,
    generic: bool = True,
) -> dict[str, Any]:
    values = []
    source_refs = []
    diagnostics = []
    for record in records:
        value = _candidate_value(record, key)
        state = _value_state(value)
        units = _unit_for(record, key)
        source_ref = record.get("source_ref") or NOT_AVAILABLE
        source_refs.append(source_ref)
        if key == "raw_persisted_scores" and state == "AVAILABLE":
            raw_scores = value if isinstance(value, list) else []
            if any(item.get("methodology") == NOT_PROVEN for item in raw_scores):
                diagnostics.append(_safe_diagnostic("SCORE_METHODOLOGY_NOT_PROVEN", "Persisted score methodology is not recorded.", source_ref))
        values.append(
            {
                "safe_read_key": record.get("safe_read_key"),
                "value": value,
                "evidence_state": state,
                "units": units,
                "value_type": value_type,
                "source_ref": source_ref,
            }
        )
    status = _dimension_status(key, values)
    return {
        "dimension_key": key,
        "display_name": display_name,
        "dimension_class": "GENERIC_EVIDENCE_DIMENSION" if generic else "CHANNEL_OR_WORKFLOW_POLICY_CONTEXT",
        "values": values,
        "comparability_status": status,
        "units": values[0]["units"] if values and status != "DIFFERENT_UNITS" else "MIXED",
        "value_type": value_type,
        "source_refs": sorted(set(source_refs)),
        "diagnostics": diagnostics,
    }


def _comparison_payload(
    registry_payload: dict[str, Any],
    *,
    candidate_keys: list[str] | None = None,
) -> dict[str, Any]:
    diagnostics: list[dict[str, str]] = list(registry_payload.get("diagnostics") or [])
    all_records = list(registry_payload.get("records") or [])
    records_by_key = {record.get("safe_read_key"): record for record in all_records if record.get("safe_read_key")}
    eligible_records = [record for record in all_records if record.get("opportunity_level") == "NICHE_LEVEL"]
    ineligible_records = [
        {
            "safe_read_key": record.get("safe_read_key"),
            "label": record.get("label") or NOT_AVAILABLE,
            "opportunity_level": record.get("opportunity_level") or "UNKNOWN",
            "diagnostic": _safe_diagnostic(
                "NOT_ELIGIBLE_FOR_NICHE_COMPARISON",
                "Only NICHE_LEVEL evidence can be used as a niche comparison column.",
                record.get("source_ref"),
            ),
        }
        for record in all_records
        if record.get("opportunity_level") != "NICHE_LEVEL"
    ]

    selected: list[dict[str, Any]] = []
    if candidate_keys:
        if len(candidate_keys) > MAX_COMPARISON_CANDIDATES:
            return _empty_comparison(
                registry_payload,
                "TOO_MANY_CANDIDATES_FOR_COMPARISON",
                f"Select no more than {MAX_COMPARISON_CANDIDATES} candidates.",
                ineligible_records,
                extra={"requested_keys": candidate_keys},
            )
        for key in candidate_keys:
            record = records_by_key.get(key)
            if not record:
                return _empty_comparison(
                    registry_payload,
                    "NICHE_COMPARISON_CANDIDATE_NOT_FOUND",
                    "A requested comparison candidate was not found.",
                    ineligible_records,
                    extra={"requested_keys": candidate_keys, "unknown_key": key},
                )
            if record.get("opportunity_level") != "NICHE_LEVEL":
                return _empty_comparison(
                    registry_payload,
                    "NOT_ELIGIBLE_FOR_NICHE_COMPARISON",
                    "A requested candidate is not NICHE_LEVEL evidence.",
                    ineligible_records,
                    extra={"requested_keys": candidate_keys, "ineligible_key": key},
                )
            selected.append(record)
    else:
        selected = eligible_records[:MAX_COMPARISON_CANDIDATES]

    if len(selected) < 2:
        return _empty_comparison(
            registry_payload,
            "INSUFFICIENT_CANDIDATES_FOR_COMPARISON",
            "At least two NICHE_LEVEL candidates are required for comparison.",
            ineligible_records,
            extra={"eligible_candidate_count": len(eligible_records), "requested_keys": candidate_keys or []},
        )

    dimensions = [
        _dimension(selected, key="audience_or_market", display_name="Audience / Target Market", value_type="object"),
        _dimension(selected, key="demand_evidence", display_name="Demand Evidence", value_type="evidence_summary"),
        _dimension(selected, key="demand_evidence_artifact_count", display_name="Demand Evidence Artifact Count", value_type="number"),
        _dimension(selected, key="competition_evidence", display_name="Competition Evidence", value_type="metric_map"),
        _dimension(selected, key="competitor_count", display_name="Competitor Count", value_type="number"),
        _dimension(selected, key="trend_freshness_evidence", display_name="Trend / Freshness Evidence", value_type="metric_map"),
        _dimension(selected, key="production_fit", display_name="Production Fit Evidence", value_type="text"),
        _dimension(selected, key="raw_persisted_scores", display_name="Raw Persisted Scores", value_type="raw_score_list"),
        _dimension(selected, key="validation_state", display_name="Validation State", value_type="text"),
        _dimension(selected, key="channel_binding", display_name="Channel Binding", value_type="text"),
        _dimension(selected, key="linked_topic_candidate_count", display_name="Linked Topic Candidate Count", value_type="number"),
        _dimension(selected, key="created_updated", display_name="Created / Updated Timestamp", value_type="object"),
        _dimension(selected, key="policy_context", display_name="Channel / Workflow Policy Context", value_type="policy_list", generic=False),
    ]
    for dimension in dimensions:
        diagnostics.extend(dimension.get("diagnostics") or [])
    return {
        "read_only": True,
        "write_actions": [],
        "comparison_id": "NOT_PERSISTED",
        "status": "AVAILABLE",
        "diagnostic": None,
        "diagnostics": diagnostics,
        "max_candidates": MAX_COMPARISON_CANDIDATES,
        "selected_candidates": [_candidate_summary(record) for record in selected],
        "ineligible_records": ineligible_records,
        "dimensions": dimensions,
        "comparability_statuses": COMPARABILITY_STATUSES,
        "ordering": "REQUESTED_ORDER" if candidate_keys else "STABLE_REGISTRY_ORDER",
        "aggregate_score": None,
        "ranking": None,
        "winner": None,
        "source_registry_status": registry_payload.get("status") or "UNKNOWN",
    }


def _empty_comparison(
    registry_payload: dict[str, Any],
    code: str,
    message: str,
    ineligible_records: list[dict[str, Any]],
    *,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    diagnostic = _safe_diagnostic(code, message)
    payload = {
        "read_only": True,
        "write_actions": [],
        "comparison_id": "NOT_PERSISTED",
        "status": "UNAVAILABLE",
        "diagnostic": diagnostic,
        "diagnostics": list(registry_payload.get("diagnostics") or []) + [diagnostic],
        "max_candidates": MAX_COMPARISON_CANDIDATES,
        "selected_candidates": [],
        "ineligible_records": ineligible_records,
        "dimensions": [],
        "comparability_statuses": COMPARABILITY_STATUSES,
        "aggregate_score": None,
        "ranking": None,
        "winner": None,
        "source_registry_status": registry_payload.get("status") or "UNKNOWN",
    }
    if extra:
        payload.update(extra)
    return payload


def build_opportunity_evidence_comparison_view(
    root: Path | str,
    *,
    candidate_keys: list[str] | None = None,
) -> dict[str, Any]:
    registry_payload = build_niche_opportunity_registry_view(root)
    return _comparison_payload(registry_payload, candidate_keys=candidate_keys)
