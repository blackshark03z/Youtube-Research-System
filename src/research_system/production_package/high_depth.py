from __future__ import annotations

import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from ..shared.storage.atomic import read_json
from .format_contract import (
    HIGH_DEPTH_PROFILE,
    evaluate_format_duration,
    narration_word_count,
    require_format_contract,
    validate_format_contract,
)


DEPTH_CONTRACT_PATH = "workflow/depth_contract.json"
EVIDENCE_COVERAGE_PATH = "workflow/evidence_coverage_contract.json"
SOURCE_DIVERSITY_PATH = "workflow/source_diversity_contract.json"
RETENTION_CONTRACT_PATH = "workflow/retention_contract.json"
ALLOWED_CHAPTER_FUNCTIONS = {
    "HOOK",
    "CONTEXT",
    "MECHANISM",
    "CASE_STUDY",
    "ESCALATION",
    "COUNTERARGUMENT",
    "CONSEQUENCE",
    "REFRAME",
    "PAYOFF",
}
SOURCE_ROLES = {
    "PRIMARY",
    "SCHOLARLY_SECONDARY",
    "INSTITUTIONAL",
    "REFERENCE",
    "COMPETITOR_LEAD",
    "CONTEXT_ONLY",
}
SUPPORTED_STATUSES = {"VERIFIED", "ATTRIBUTED", "DISPUTED"}


def _gate(*, failures: list[dict[str, str]], warnings: list[dict[str, str]], metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "BLOCKED" if failures else "WARNING" if warnings else "PASS",
        "failures": failures,
        "warnings": warnings,
        "metrics": metrics,
    }


def _failure(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _warning(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _load_object(project_dir: Path, relative_path: str) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    path = project_dir / relative_path
    if not path.is_file():
        return None, [_failure("CONTRACT_MISSING", f"Required contract is missing: {relative_path}")]
    value = read_json(path)
    if not isinstance(value, dict):
        return None, [_failure("CONTRACT_INVALID", f"Contract must contain an object: {relative_path}")]
    return value, []


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _depth_gate(depth: dict[str, Any] | None, minimum_chapters: int) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if depth is None:
        return _gate(failures=[_failure("DEPTH_CONTRACT_MISSING", "Depth Contract is required.")], warnings=[], metrics={})
    required = (
        "central_question",
        "audience_promise",
        "causal_or_narrative_progression",
        "counterargument_or_contested_interpretation",
        "major_reframe",
        "ending_payoff",
    )
    for field in required:
        if not _nonempty(depth.get(field)):
            failures.append(_failure("DEPTH_FIELD_MISSING", f"Depth Contract field is required: {field}"))
    applications = depth.get("case_studies_or_evidence_applications")
    if not isinstance(applications, list) or not any(_nonempty(item) for item in applications):
        failures.append(_failure("CASE_STUDY_OR_APPLICATION_MISSING", "At least one case study or evidence application is required."))
    if depth.get("ending_answers_audience_promise") is not True:
        failures.append(_failure("ENDING_PROMISE_UNRESOLVED", "Ending must explicitly answer the opening audience promise."))

    chapters = depth.get("chapters")
    if not isinstance(chapters, list):
        chapters = []
        failures.append(_failure("CHAPTER_METADATA_MISSING", "Depth Contract chapters must be an array."))
    if len(chapters) < minimum_chapters:
        failures.append(_failure("DEPTH_CHAPTER_COUNT_BELOW_MINIMUM", f"Depth Contract has {len(chapters)} chapters; minimum is {minimum_chapters}."))
    required_chapter_fields = (
        "chapter_id",
        "chapter_title",
        "chapter_purpose",
        "central_question_progress",
        "narrative_or_argument_function",
        "transition_from_previous",
        "payoff_or_open_loop",
    )
    chapter_ids: list[str] = []
    functions: list[str] = []
    chapter_evidence_counts: dict[str, int] = {}
    all_evidence_ids: list[str] = []
    substantive = 0
    for index, chapter in enumerate(chapters):
        if not isinstance(chapter, dict):
            failures.append(_failure("CHAPTER_METADATA_INVALID", f"Chapter {index + 1} metadata must be an object."))
            continue
        chapter_id = str(chapter.get("chapter_id", ""))
        chapter_ids.append(chapter_id)
        for field in required_chapter_fields:
            if not _nonempty(chapter.get(field)):
                failures.append(_failure("CHAPTER_FIELD_MISSING", f"Chapter {chapter_id or index + 1} is missing {field}."))
        evidence_ids = chapter.get("new_evidence_ids")
        if not isinstance(evidence_ids, list):
            failures.append(_failure("CHAPTER_EVIDENCE_INVALID", f"Chapter {chapter_id or index + 1} new_evidence_ids must be an array."))
            evidence_ids = []
        chapter_evidence_counts[chapter_id or str(index + 1)] = len(set(map(str, evidence_ids)))
        all_evidence_ids.extend(map(str, evidence_ids))
        estimated_words = chapter.get("estimated_word_count")
        if isinstance(estimated_words, bool) or not isinstance(estimated_words, int) or estimated_words <= 0:
            failures.append(_failure("CHAPTER_WORD_ESTIMATE_INVALID", f"Chapter {chapter_id or index + 1} needs a positive estimated_word_count."))
        function = str(chapter.get("narrative_or_argument_function", ""))
        functions.append(function)
        if function not in ALLOWED_CHAPTER_FUNCTIONS:
            failures.append(_failure("CHAPTER_FUNCTION_INVALID", f"Chapter {chapter_id or index + 1} has invalid function {function!r}."))
        advances = _nonempty(chapter.get("central_question_progress"))
        adds_value = bool(evidence_ids) or advances or _nonempty(chapter.get("payoff_or_open_loop"))
        if not advances:
            failures.append(_failure("CENTRAL_QUESTION_NOT_ADVANCED", f"Chapter {chapter_id or index + 1} does not advance the central question."))
        if not adds_value:
            failures.append(_failure("CHAPTER_NO_SUBSTANTIVE_PROGRESSION", f"Chapter {chapter_id or index + 1} adds no evidence, progression, or payoff."))
        else:
            substantive += 1
        if index and function == functions[index - 1] and not _nonempty(chapter.get("duplicate_function_justification")):
            failures.append(_failure("ADJACENT_CHAPTER_FUNCTION_DUPLICATED", f"Adjacent chapters repeat {function} without justification."))
    if len(chapter_ids) != len(set(chapter_ids)):
        failures.append(_failure("CHAPTER_ID_DUPLICATED", "Depth Contract chapter IDs must be unique."))
    duplicate_evidence_ids = sorted(source_id for source_id, count in Counter(all_evidence_ids).items() if count > 1)
    if duplicate_evidence_ids:
        warnings.append(_warning("DUPLICATE_EVIDENCE_REFERENCE", "Evidence is reused across chapters and requires a new interpretation: " + ", ".join(duplicate_evidence_ids)))
    if "CASE_STUDY" not in functions and "CONSEQUENCE" not in functions:
        failures.append(_failure("CONCRETE_APPLICATION_FUNCTION_MISSING", "A case-study or consequence chapter is required."))
    if "COUNTERARGUMENT" not in functions:
        failures.append(_failure("COUNTERARGUMENT_FUNCTION_MISSING", "A counterargument or contested-interpretation chapter is required."))
    if "REFRAME" not in functions:
        failures.append(_failure("MAJOR_REFRAME_FUNCTION_MISSING", "A major reframe chapter is required."))
    if "PAYOFF" not in functions:
        failures.append(_failure("PAYOFF_FUNCTION_MISSING", "An ending payoff chapter is required."))
    return _gate(
        failures=failures,
        warnings=warnings,
        metrics={
            "chapter_count": len(chapters),
            "substantive_progression_chapters": substantive,
            "chapter_functions": functions,
            "chapter_evidence_counts": chapter_evidence_counts,
            "duplicate_evidence_references": duplicate_evidence_ids,
            "central_question": depth.get("central_question"),
            "audience_promise": depth.get("audience_promise"),
        },
    )


def _ledger(project_dir: Path) -> list[dict[str, Any]]:
    path = project_dir / "workflow" / "evidence_ledger.json"
    if not path.is_file():
        return []
    value = read_json(path)
    return value if isinstance(value, list) else []


def _evidence_gate(project_dir: Path, coverage: dict[str, Any] | None, minimum_sections: int) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if coverage is None:
        return _gate(failures=[_failure("EVIDENCE_COVERAGE_CONTRACT_MISSING", "Evidence Coverage Contract is required.")], warnings=[], metrics={})
    entries = _ledger(project_dir)
    by_id = {str(item.get("evidence_entry_id")): item for item in entries}
    claims = coverage.get("major_claims")
    if not isinstance(claims, list) or not claims:
        claims = []
        failures.append(_failure("MAJOR_CLAIMS_MISSING", "Evidence Coverage Contract must enumerate major claims."))
    linked = verified = attributed = disputed = unsupported = 0
    sections: set[str] = set()
    referenced_evidence: set[str] = set()
    disputed_claim_ids: set[str] = set()
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            failures.append(_failure("MAJOR_CLAIM_INVALID", f"Major claim {index + 1} must be an object."))
            continue
        claim_id = str(claim.get("claim_id", f"claim_{index + 1}"))
        section_id = str(claim.get("section_id", ""))
        evidence_ids = claim.get("evidence_entry_ids")
        if not section_id:
            failures.append(_failure("MAJOR_CLAIM_SECTION_MISSING", f"Major claim {claim_id} has no section_id."))
        if not isinstance(evidence_ids, list) or not evidence_ids:
            failures.append(_failure("MAJOR_CLAIM_UNLINKED", f"Major claim {claim_id} has no Evidence Ledger link."))
            continue
        linked += 1
        sections.add(section_id)
        statuses: set[str] = set()
        for evidence_id in evidence_ids:
            referenced_evidence.add(str(evidence_id))
            entry = by_id.get(str(evidence_id))
            if entry is None:
                failures.append(_failure("EVIDENCE_ENTRY_NOT_FOUND", f"Major claim {claim_id} references missing evidence {evidence_id}."))
                continue
            statuses.add(str(entry.get("claim_status", "")).upper())
        if "FALSE" in statuses or "UNSUPPORTED" in statuses:
            unsupported += 1
            failures.append(_failure("UNSUPPORTED_OR_FALSE_MAJOR_CLAIM", f"Major claim {claim_id} uses unsupported or false evidence."))
        elif "DISPUTED" in statuses:
            disputed += 1
            disputed_claim_ids.add(claim_id)
            if not _nonempty(claim.get("attribution")):
                failures.append(_failure("DISPUTED_CLAIM_UNATTRIBUTED", f"Disputed major claim {claim_id} requires attribution."))
        elif "ATTRIBUTED" in statuses:
            attributed += 1
        elif "VERIFIED" in statuses:
            verified += 1
        elif statuses:
            failures.append(_failure("CLAIM_STATUS_NOT_SUPPORTING", f"Major claim {claim_id} lacks a supporting claim status."))
    if len(sections) < minimum_sections:
        failures.append(_failure("EVIDENCE_BEARING_SECTIONS_BELOW_MINIMUM", f"Evidence-bearing sections total {len(sections)}; minimum is {minimum_sections}."))
    if coverage.get("conclusion_within_evidence") is not True:
        failures.append(_failure("CONCLUSION_EXCEEDS_EVIDENCE", "Conclusion must not make a stronger claim than the evidence supports."))
    if coverage.get("package_promise_supported") is not True:
        failures.append(_failure("PACKAGE_PROMISE_COVERAGE_TOO_THIN", "Evidence coverage is too thin for the package promise."))
    conclusion_claim_ids = coverage.get("conclusion_claim_ids")
    known_claim_ids = {str(claim.get("claim_id")) for claim in claims if isinstance(claim, dict)}
    if not isinstance(conclusion_claim_ids, list) or not conclusion_claim_ids or not set(map(str, conclusion_claim_ids)) <= known_claim_ids:
        failures.append(_failure("CONCLUSION_CLAIM_LINK_INVALID", "Conclusion must link to one or more enumerated major claims."))
    source_ids = {
        str(ref.get("reference_id"))
        for evidence_id in referenced_evidence
        for ref in by_id.get(evidence_id, {}).get("source_references", [])
        if ref.get("reference_id")
    }
    return _gate(
        failures=failures,
        warnings=warnings,
        metrics={
            "total_major_claims": len(claims),
            "claims_linked_to_evidence_ledger": linked,
            "verified_claims": verified,
            "attributed_claims": attributed,
            "disputed_claims": disputed,
            "unsupported_claims": unsupported,
            "evidence_bearing_section_count": len(sections),
            "source_count": len(source_ids),
            "referenced_evidence_ids": sorted(referenced_evidence),
            "disputed_claim_ids": sorted(disputed_claim_ids),
        },
    )


def _source_gate(project_dir: Path, coverage: dict[str, Any] | None, source_contract: dict[str, Any] | None) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if source_contract is None:
        return _gate(failures=[_failure("SOURCE_DIVERSITY_CONTRACT_MISSING", "Source Diversity Contract is required.")], warnings=[], metrics={})
    sources = source_contract.get("sources")
    if not isinstance(sources, list) or not sources:
        sources = []
        failures.append(_failure("SOURCE_CATALOG_MISSING", "Source Diversity Contract must classify sources."))
    by_source: dict[str, dict[str, Any]] = {}
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            failures.append(_failure("SOURCE_CLASSIFICATION_INVALID", f"Source {index + 1} must be an object."))
            continue
        source_id = str(source.get("source_id", ""))
        role = str(source.get("source_role", ""))
        if not source_id or source_id in by_source:
            failures.append(_failure("SOURCE_ID_INVALID", "Source IDs must be present and unique."))
            continue
        by_source[source_id] = source
        if role not in SOURCE_ROLES:
            failures.append(_failure("SOURCE_ROLE_INVALID", f"Source {source_id} has invalid role {role!r}."))
        if not _nonempty(source.get("independence_group")):
            failures.append(_failure("SOURCE_INDEPENDENCE_MISSING", f"Source {source_id} needs an independence_group."))
        if not isinstance(source.get("claims_supported"), list):
            failures.append(_failure("SOURCE_CLAIMS_INVALID", f"Source {source_id} claims_supported must be an array."))
        if source.get("relevance_status") in {"STALE", "QUESTIONABLE"}:
            warnings.append(_warning("SOURCE_DATE_OR_RELEVANCE_CONCERN", f"Source {source_id} has relevance status {source.get('relevance_status')}."))
    ledger = _ledger(project_dir)
    by_evidence = {str(item.get("evidence_entry_id")): item for item in ledger}
    for entry in ledger:
        for reference in entry.get("source_references", []):
            source_id = str(reference.get("reference_id", ""))
            reference_type = str(reference.get("reference_type", "")).lower()
            classified_role = str(by_source.get(source_id, {}).get("source_role", ""))
            if "competitor" in reference_type and "transcript" in reference_type and classified_role not in {"COMPETITOR_LEAD", "CONTEXT_ONLY"}:
                failures.append(_failure("COMPETITOR_TRANSCRIPT_USED_AS_HISTORICAL_SOURCE", f"Competitor transcript {source_id} cannot validate a historical claim."))
    claims = coverage.get("major_claims", []) if coverage else []
    source_claim_count: Counter[str] = Counter()
    unresolved_gaps: list[str] = []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        claim_id = str(claim.get("claim_id", ""))
        source_ids = {
            str(ref.get("reference_id"))
            for evidence_id in claim.get("evidence_entry_ids", [])
            for ref in by_evidence.get(str(evidence_id), {}).get("source_references", [])
            if ref.get("reference_id")
        }
        missing = sorted(source_ids - set(by_source))
        if missing:
            failures.append(_failure("SOURCE_ROLE_UNCLASSIFIED", f"Claim {claim_id} uses unclassified sources: {', '.join(missing)}."))
            unresolved_gaps.append(f"{claim_id}: unclassified sources {', '.join(missing)}")
        classified = [by_source[source_id] for source_id in source_ids if source_id in by_source]
        for source in classified:
            if claim_id not in set(map(str, source.get("claims_supported", []))):
                failures.append(_failure("SOURCE_CLAIM_LINK_MISMATCH", f"Source {source.get('source_id')} does not disclose support for claim {claim_id}."))
        validating = [source for source in classified if source.get("source_role") not in {"COMPETITOR_LEAD", "CONTEXT_ONLY"}]
        if classified and not validating:
            failures.append(_failure("NON_VALIDATING_SOURCE_ROLE", f"Claim {claim_id} relies only on competitor leads or context-only sources."))
            unresolved_gaps.append(f"{claim_id}: no independently validating source role")
        for source_id in source_ids:
            source_claim_count[source_id] += 1
        is_disputed = any(
            str(by_evidence.get(str(evidence_id), {}).get("claim_status", "")).upper() == "DISPUTED"
            for evidence_id in claim.get("evidence_entry_ids", [])
        )
        if claim_id and is_disputed:
            groups = {str(source.get("independence_group")) for source in validating}
            if len(groups) < 2:
                warnings.append(_warning("INSUFFICIENT_OPPOSING_INTERPRETATION", f"Disputed claim {claim_id} has fewer than two independent perspectives."))
    if source_contract.get("evidence_incomplete") is True and not _nonempty(source_contract.get("incomplete_evidence_disclosure")):
        failures.append(_failure("INCOMPLETE_EVIDENCE_NOT_DISCLOSED", "Incomplete evidence must be disclosed in the package."))
    if source_contract.get("contested_evidence") is True and not _nonempty(source_contract.get("contested_evidence_disclosure")):
        failures.append(_failure("CONTESTED_EVIDENCE_NOT_DISCLOSED", "Contested evidence must be disclosed in the package."))
    roles = Counter(str(source.get("source_role")) for source in by_source.values())
    if source_contract.get("primary_source_reasonably_available") is True and roles["PRIMARY"] == 0:
        warnings.append(_warning("PRIMARY_SOURCE_MISSING", "A primary source appears reasonably available but none is classified."))
    major_claim_count = max(len(claims), 1)
    concentrated = [source_id for source_id, count in source_claim_count.items() if count / major_claim_count > 0.6 and len(claims) >= 3]
    if concentrated:
        warnings.append(_warning("SOURCE_CONCENTRATION_RISK", "One source supports more than 60% of major claims: " + ", ".join(sorted(concentrated))))
    if len({role for role in roles if role not in {"COMPETITOR_LEAD", "CONTEXT_ONLY"}}) < 2:
        warnings.append(_warning("SOURCE_TYPE_DIVERSITY_THIN", "Fewer than two validating source-role types are present."))
    return _gate(
        failures=failures,
        warnings=warnings,
        metrics={
            "source_count": len(by_source),
            "source_role_counts": dict(sorted(roles.items())),
            "source_type_diversity": len(roles),
            "independent_source_groups": len({str(item.get("independence_group")) for item in by_source.values()}),
            "primary_source_coverage": roles["PRIMARY"],
            "scholarly_or_institutional_coverage": roles["SCHOLARLY_SECONDARY"] + roles["INSTITUTIONAL"],
            "source_concentration_risk": sorted(concentrated),
            "unresolved_evidence_gaps": unresolved_gaps,
            "sources": [
                {
                    "source_id": source_id,
                    "source_role": source.get("source_role"),
                    "claims_supported": source.get("claims_supported", []),
                    "independence_group": source.get("independence_group"),
                }
                for source_id, source in sorted(by_source.items())
            ],
        },
    )


def _retention_gate(retention: dict[str, Any] | None, depth: dict[str, Any] | None, narration_chapters: int) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if retention is None:
        return _gate(failures=[_failure("RETENTION_CONTRACT_MISSING", "Retention Contract is required.")], warnings=[], metrics={})
    hook = retention.get("hook")
    if not isinstance(hook, dict) or not _nonempty(hook.get("hook_text")):
        failures.append(_failure("HOOK_MISSING", "Retention Contract requires a clear hook."))
        hook = {}
    if hook.get("hook_type") == "GENERIC_BACKGROUND":
        failures.append(_failure("HOOK_GENERIC_BACKGROUND", "Hook cannot consist only of generic background."))
    proof_seconds = hook.get("package_proof_seconds")
    if isinstance(proof_seconds, bool) or not isinstance(proof_seconds, (int, float)) or proof_seconds < 0 or proof_seconds > 60:
        failures.append(_failure("PACKAGE_PROOF_NOT_EARLY", "Package proof must occur within the first 60 seconds."))
    required = (
        "central_question",
        "escalation_or_progression",
        "concrete_human_consequence_or_case_study",
        "major_reframe",
        "ending_payoff",
    )
    for field in required:
        if not _nonempty(retention.get(field)):
            failures.append(_failure("RETENTION_FIELD_MISSING", f"Retention Contract field is required: {field}"))
    loops = retention.get("open_loop_plan")
    if not isinstance(loops, list) or not any(_nonempty(item) for item in loops):
        failures.append(_failure("OPEN_LOOP_PLAN_MISSING", "Retention Contract requires an open-loop plan."))
    if retention.get("title_promise_addressed_early") is not True:
        failures.append(_failure("TITLE_PROMISE_NOT_ADDRESSED_EARLY", "Title promise must be addressed early."))
    if retention.get("ending_resolves_central_question") is not True:
        failures.append(_failure("ENDING_DOES_NOT_RESOLVE_QUESTION", "Ending must resolve the central question instead of only summarizing."))
    if retention.get("materially_matches_narration") is not True:
        failures.append(_failure("RETENTION_NARRATION_DIVERGENCE", "Retention outline and narration structure materially diverge."))
    chapters = retention.get("chapters")
    if not isinstance(chapters, list):
        chapters = []
        failures.append(_failure("RETENTION_CHAPTERS_MISSING", "Retention Contract chapters must be an array."))
    required_chapter_fields = (
        "chapter_id",
        "viewer_question_active",
        "new_information",
        "tension_or_curiosity_mechanism",
        "transition",
        "next_open_loop",
        "payoff_delivered",
    )
    for index, chapter in enumerate(chapters):
        if not isinstance(chapter, dict):
            failures.append(_failure("RETENTION_CHAPTER_INVALID", f"Retention chapter {index + 1} must be an object."))
            continue
        for field in required_chapter_fields:
            if not _nonempty(chapter.get(field)):
                failures.append(_failure("RETENTION_CHAPTER_FIELD_MISSING", f"Retention chapter {chapter.get('chapter_id', index + 1)} is missing {field}."))
    depth_ids = [str(item.get("chapter_id")) for item in (depth or {}).get("chapters", []) if isinstance(item, dict)]
    retention_ids = [str(item.get("chapter_id")) for item in chapters if isinstance(item, dict)]
    if depth_ids != retention_ids or (narration_chapters and narration_chapters != len(depth_ids)):
        failures.append(_failure("CHAPTER_STRUCTURE_DIVERGENCE", "Depth, retention, and narration chapter structures must match."))
    return _gate(
        failures=failures,
        warnings=warnings,
        metrics={
            "hook_type": hook.get("hook_type"),
            "package_proof_seconds": proof_seconds,
            "open_loop_count": len(loops or []),
            "retention_chapter_count": len(chapters),
        },
    )


def _normalized(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _narration_sections(markdown: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"^#{1,3}\s+(.+)$", markdown, flags=re.MULTILINE))
    if not matches:
        return [("narration", markdown)]
    return [
        (match.group(1).strip(), markdown[match.end(): matches[index + 1].start() if index + 1 < len(matches) else len(markdown)])
        for index, match in enumerate(matches)
    ]


def _anti_padding_gate(narration: str, format_report: dict[str, Any], depth_gate: dict[str, Any]) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", narration) if len(_normalized(part).split()) >= 8 and not part.lstrip().startswith("#")]
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", narration) if len(_normalized(part).split()) >= 8]
    normalized_paragraphs = [_normalized(value) for value in paragraphs]
    normalized_sentences = [_normalized(value) for value in sentences]
    duplicate_paragraph_pairs: list[tuple[int, int]] = []
    for left in range(len(normalized_paragraphs)):
        for right in range(left + 1, len(normalized_paragraphs)):
            if SequenceMatcher(None, normalized_paragraphs[left], normalized_paragraphs[right]).ratio() >= 0.92:
                duplicate_paragraph_pairs.append((left, right))
    sentence_counts = Counter(normalized_sentences)
    repeated_sentences = {sentence: count for sentence, count in sentence_counts.items() if count > 1}
    duplicate_words = sum(len(sentence.split()) * (count - 1) for sentence, count in repeated_sentences.items())
    duplicate_words += sum(len(normalized_paragraphs[right].split()) for _, right in duplicate_paragraph_pairs)
    sections = _narration_sections(narration)
    novelty: dict[str, float] = {}
    low_information: list[str] = []
    word_concentration: dict[str, float] = {}
    chapter_evidence_density: dict[str, float] = {}
    evidence_counts = depth_gate.get("metrics", {}).get("chapter_evidence_counts", {})
    evidence_count_values = list(evidence_counts.values())
    total_words = max(narration_word_count(narration), 1)
    for section_index, (title, body) in enumerate(sections):
        chapter_sentences = [_normalized(value) for value in re.split(r"(?<=[.!?])\s+", body) if len(_normalized(value).split()) >= 5]
        score = round(len(set(chapter_sentences)) / len(chapter_sentences), 3) if chapter_sentences else 0.0
        novelty[title] = score
        chapter_words = narration_word_count(body)
        word_concentration[title] = round(chapter_words / total_words, 3)
        evidence_count = evidence_count_values[section_index] if section_index < len(evidence_count_values) else 0
        chapter_evidence_density[title] = round((evidence_count / chapter_words) * 1000, 3) if chapter_words else 0.0
        if len(chapter_sentences) >= 4 and score < 0.5:
            low_information.append(title)
    if low_information:
        failures.append(_failure("CHAPTER_NOVELTY_TOO_LOW", "One or more chapters rely primarily on repeated sentences: " + ", ".join(low_information)))
    words = int(format_report.get("narration_word_count", 0))
    effective_words = max(words - duplicate_words, 0)
    minimum_words = int(format_report.get("minimum_narration_words", 0) or 0)
    minimum_duration = float(format_report.get("minimum_duration_seconds", 0) or 0)
    rate = float(format_report.get("selected_speaking_rate_wpm", 150) or 150)
    effective_duration = round((effective_words / rate) * 60, 3) if effective_words else 0.0
    if duplicate_words >= 100 and effective_words < minimum_words:
        failures.append(_failure("WORD_MINIMUM_REACHED_BY_DUPLICATION", "Minimum narration word count is reached only through duplicated prose."))
    if duplicate_words >= 100 and effective_duration < minimum_duration <= float(format_report.get("estimated_duration_seconds", 0) or 0):
        failures.append(_failure("DURATION_MINIMUM_REACHED_BY_DUPLICATION", "Minimum duration is reached only through duplicated prose."))
    if duplicate_paragraph_pairs or repeated_sentences:
        warnings.append(_warning("REPEATED_PROSE_DETECTED", "Repeated normalized sentences or highly similar paragraphs were detected."))
    if any(value > 0.35 for value in word_concentration.values()) and len(sections) > 2:
        warnings.append(_warning("WORD_COUNT_CONCENTRATION", "More than 35% of narration words are concentrated in one chapter."))
    soft_max = format_report.get("soft_maximum_duration_seconds")
    if soft_max and float(format_report.get("estimated_duration_seconds", 0)) > float(soft_max) and (low_information or depth_gate["status"] == "BLOCKED"):
        failures.append(_failure("SOFT_MAX_WITH_DEPTH_OR_NOVELTY_FAILURE", "Narration exceeds the soft maximum while depth or novelty checks fail."))
    inflated_transition_count = len(re.findall(r"\b(?:in other words|as we have seen|it is important to note|to understand this)\b", narration, flags=re.IGNORECASE))
    if inflated_transition_count >= 5:
        warnings.append(_warning("INFLATED_TRANSITIONS", "Repeated low-information transition phrases were detected."))
    first_text = _normalized(sections[0][1]) if sections else ""
    last_text = _normalized(sections[-1][1]) if sections else ""
    conclusion_intro_similarity = round(SequenceMatcher(None, first_text, last_text).ratio(), 3) if first_text and last_text else 0.0
    chronology_markers = len(re.findall(r"\b(?:then|next|after that|years later|centuries later)\b", narration, flags=re.IGNORECASE))
    repeated_thesis = sum(count - 1 for sentence, count in repeated_sentences.items() if "central question" in sentence or "main point" in sentence)
    repeated_definitions = sum(count - 1 for sentence, count in repeated_sentences.items() if " means " in f" {sentence} " or "defined as" in sentence)
    repeated_context = sum(count - 1 for sentence, count in repeated_sentences.items() if "background" in sentence or "context" in sentence)
    return _gate(
        failures=failures,
        warnings=warnings,
        metrics={
            "repeated_normalized_sentence_count": sum(count - 1 for count in repeated_sentences.values()),
            "similar_paragraph_pair_count": len(duplicate_paragraph_pairs),
            "estimated_duplicate_word_count": duplicate_words,
            "effective_novel_word_count": effective_words,
            "effective_duration_without_duplicates_seconds": effective_duration,
            "chapter_novelty": novelty,
            "chapter_word_concentration": word_concentration,
            "chapter_evidence_density_per_1000_words": chapter_evidence_density,
            "low_information_sections": low_information,
            "inflated_transition_count": inflated_transition_count,
            "unnecessary_chronology_marker_count": chronology_markers,
            "repeated_thesis_statement_count": repeated_thesis,
            "repeated_definition_count": repeated_definitions,
            "repeated_historical_context_count": repeated_context,
            "multiple_sentences_same_point_count": sum(count - 1 for count in repeated_sentences.values()),
            "conclusion_introduction_similarity": conclusion_intro_similarity,
            "duplicate_evidence_references_without_new_interpretation": depth_gate.get("metrics", {}).get("duplicate_evidence_references", []),
        },
    )


def _not_applicable_gate() -> dict[str, Any]:
    return {"status": "PASS", "applicable": False, "failures": [], "warnings": [], "metrics": {}}


def validate_high_depth_project(
    project_dir: Path | str,
    *,
    stage: str = "EXPORT",
    contract_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    try:
        contract = validate_format_contract(contract_override) if contract_override else require_format_contract(project_dir)
    except (OSError, ValueError) as exc:
        format_gate = _gate(
            failures=[_failure("CONTENT_FORMAT_MISSING_OR_INVALID", str(exc))],
            warnings=[],
            metrics={},
        )
        gates = {
            "depth": _not_applicable_gate(),
            "evidence_coverage": _not_applicable_gate(),
            "source_diversity": _not_applicable_gate(),
            "retention": _not_applicable_gate(),
            "anti_padding": _not_applicable_gate(),
            "format": format_gate,
        }
        blocker = {"gate": "format", **format_gate["failures"][0]}
        return {
            "schema": "high-depth-long-form-validation/v1.1",
            "stage": stage,
            "selected_format_profile": None,
            "central_question": None,
            "audience_promise": None,
            "gates": gates,
            "overall_verdict": "BLOCKED",
            "blockers": [blocker],
            "warnings": [],
            "required_remediation": [blocker["message"]],
        }
    high_depth = contract.get("selected_format_profile") == HIGH_DEPTH_PROFILE
    format_report = evaluate_format_duration(project_dir, contract_override=contract)
    if not high_depth:
        if stage == "PACKAGE_APPROVAL":
            format_gate = {"status": "PASS", "failures": [], "warnings": [], "metrics": {"contract_valid": True, "narration_validation_deferred": True}}
        else:
            format_gate = _gate(
                failures=list(format_report["validation_failures"]),
                warnings=list(format_report["validation_warnings"]),
                metrics=format_report,
            )
        gates = {
            "depth": _not_applicable_gate(),
            "evidence_coverage": _not_applicable_gate(),
            "source_diversity": _not_applicable_gate(),
            "retention": _not_applicable_gate(),
            "anti_padding": _not_applicable_gate(),
            "format": format_gate,
        }
    else:
        depth, _ = _load_object(project_dir, DEPTH_CONTRACT_PATH)
        coverage, _ = _load_object(project_dir, EVIDENCE_COVERAGE_PATH)
        source_contract, _ = _load_object(project_dir, SOURCE_DIVERSITY_PATH)
        retention, _ = _load_object(project_dir, RETENTION_CONTRACT_PATH)
        narration_path = project_dir / "workflow" / "narration_v1.md"
        if not narration_path.is_file():
            narration_path = project_dir / "content.md"
        narration = narration_path.read_text(encoding="utf-8") if narration_path.is_file() else ""
        minimum_chapters = int(contract.get("minimum_chapters", 7))
        minimum_sections = int(contract.get("minimum_evidence_bearing_sections", 6))
        depth_result = _depth_gate(depth, minimum_chapters)
        evidence_result = _evidence_gate(project_dir, coverage, minimum_sections)
        source_result = _source_gate(project_dir, coverage, source_contract)
        retention_result = _retention_gate(retention, depth, int(format_report.get("chapter_count", 0)))
        if stage == "PACKAGE_APPROVAL":
            format_gate = {"status": "PASS", "failures": [], "warnings": [], "metrics": {"contract_valid": True, "narration_validation_deferred": True}}
            anti_padding = {"status": "PASS", "applicable": True, "deferred": True, "failures": [], "warnings": [], "metrics": {}}
        else:
            format_gate = _gate(
                failures=list(format_report["validation_failures"]),
                warnings=list(format_report["validation_warnings"]),
                metrics=format_report,
            )
            anti_padding = _anti_padding_gate(narration, format_report, depth_result)
        gates = {
            "depth": depth_result,
            "evidence_coverage": evidence_result,
            "source_diversity": source_result,
            "retention": retention_result,
            "anti_padding": anti_padding,
            "format": format_gate,
        }
    blockers = [
        {"gate": name, **failure}
        for name, gate in gates.items()
        for failure in gate.get("failures", [])
    ]
    warnings = [
        {"gate": name, **warning}
        for name, gate in gates.items()
        for warning in gate.get("warnings", [])
    ]
    verdict = "BLOCKED" if blockers else "WARNING" if warnings else "PASS"
    depth_metrics = gates["depth"].get("metrics", {})
    return {
        "schema": "high-depth-long-form-validation/v1.1",
        "stage": stage,
        "selected_format_profile": contract.get("selected_format_profile"),
        "central_question": depth_metrics.get("central_question"),
        "audience_promise": depth_metrics.get("audience_promise"),
        "gates": gates,
        "overall_verdict": verdict,
        "blockers": blockers,
        "warnings": warnings,
        "required_remediation": [item["message"] for item in blockers],
    }
