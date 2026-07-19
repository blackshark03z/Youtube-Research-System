from __future__ import annotations

from pathlib import Path
from typing import Any

from research_system.content_development.narration.service import write_narration
from research_system.content_development.package.service import create_package
from research_system.content_development.projects.service import transition_project
from research_system.content_development.red_team.service import run_red_team
from research_system.content_development.research.evidence_ledger import write_evidence_ledger
from research_system.content_development.research.research_pack import write_research_pack
from research_system.content_development.retention.service import write_retention_outline
from research_system.content_development.service import finalize_content
from research_system.production_package.format_contract import HIGH_DEPTH_PROFILE, select_content_format
from research_system.shared.storage.atomic import atomic_write_json

from tests.fixtures.phase6_fixture import FIXED_CLOCK, create_fixture_project


CHAPTER_FUNCTIONS = (
    "HOOK",
    "CONTEXT",
    "MECHANISM",
    "CASE_STUDY",
    "COUNTERARGUMENT",
    "CONSEQUENCE",
    "REFRAME",
    "PAYOFF",
)


def high_depth_contracts(project_id: str) -> dict[str, dict[str, Any]]:
    chapters = []
    retention_chapters = []
    major_claims = []
    sources = []
    for index, function in enumerate(CHAPTER_FUNCTIONS, 1):
        chapter_id = f"chapter_{index:02d}"
        evidence_id = f"evidence_{index:02d}"
        claim_id = f"claim_{index:02d}"
        source_id = f"source_{index:02d}"
        chapters.append({
            "chapter_id": chapter_id,
            "chapter_title": f"Evidence Step {index}",
            "chapter_purpose": f"Advance causal step {index} with a distinct historical application.",
            "central_question_progress": f"Resolve part {index} of why the outcome occurred.",
            "new_evidence_ids": [evidence_id],
            "narrative_or_argument_function": function,
            "transition_from_previous": "Open the argument." if index == 1 else f"Carry the unresolved consequence from step {index - 1}.",
            "payoff_or_open_loop": "Establish the opening stakes." if index == 1 else f"Pay off step {index - 1} and open step {index}.",
            "estimated_word_count": 295,
        })
        retention_chapters.append({
            "chapter_id": chapter_id,
            "viewer_question_active": f"What changes at causal step {index}?",
            "new_information": f"Distinct evidence application {index}.",
            "tension_or_curiosity_mechanism": f"A consequence from step {index} complicates the expected explanation.",
            "transition": f"Move from consequence {index} to the next causal test.",
            "next_open_loop": f"Test the implication introduced by evidence {index}.",
            "payoff_delivered": f"Resolve the question opened by the previous step at chapter {index}.",
        })
        major_claims.append({
            "claim_id": claim_id,
            "section_id": chapter_id,
            "evidence_entry_ids": [evidence_id],
            "attribution": "",
        })
        roles = ("PRIMARY", "SCHOLARLY_SECONDARY", "INSTITUTIONAL", "REFERENCE")
        sources.append({
            "source_id": source_id,
            "source_role": roles[(index - 1) % len(roles)],
            "claims_supported": [claim_id],
            "independence_group": f"independent_group_{index:02d}",
            "relevance_status": "CURRENT",
        })
    return {
        "depth": {
            "schema": "research-depth-contract/v1.1",
            "content_project_id": project_id,
            "central_question": "Why did success create a different political dependency?",
            "audience_promise": "Show the causal chain through people, evidence, and a final reframe.",
            "causal_or_narrative_progression": "Stakes, context, mechanism, case, challenge, consequence, reframe, payoff.",
            "case_studies_or_evidence_applications": ["Citizen household", "Veteran dependency"],
            "counterargument_or_contested_interpretation": "Material pressure and political agency are weighed separately.",
            "major_reframe": "Victory changed who could credibly deliver security and reward.",
            "ending_payoff": "The ending answers why private loyalty became rational without erasing civic agency.",
            "ending_answers_audience_promise": True,
            "chapters": chapters,
        },
        "evidence": {
            "schema": "research-evidence-coverage-contract/v1.1",
            "content_project_id": project_id,
            "major_claims": major_claims,
            "conclusion_claim_ids": ["claim_07", "claim_08"],
            "conclusion_within_evidence": True,
            "package_promise_supported": True,
        },
        "sources": {
            "schema": "research-source-diversity-contract/v1.1",
            "content_project_id": project_id,
            "sources": sources,
            "primary_source_reasonably_available": True,
            "evidence_incomplete": False,
            "incomplete_evidence_disclosure": "",
            "contested_evidence": False,
            "contested_evidence_disclosure": "",
        },
        "retention": {
            "schema": "research-retention-contract/v1.1",
            "content_project_id": project_id,
            "hook": {
                "hook_type": "CONCRETE_CONSEQUENCE",
                "hook_text": "A person returns from victory and finds the promised security controlled by someone else.",
                "package_proof_seconds": 20,
            },
            "central_question": "Why did success create a different political dependency?",
            "open_loop_plan": ["Who controls reward?", "Why does loyalty move?"],
            "escalation_or_progression": "Each chapter tests a stronger causal link.",
            "concrete_human_consequence_or_case_study": "A household and veteran carry the institutional consequence.",
            "major_reframe": "The loyalty shift is an incentive outcome, not a sudden cultural collapse.",
            "ending_payoff": "The final chapter resolves the title promise through the tested causal chain.",
            "title_promise_addressed_early": True,
            "ending_resolves_central_question": True,
            "materially_matches_narration": True,
            "chapters": retention_chapters,
        },
    }


def high_depth_narration(*, repeated: bool = False) -> str:
    chapter_vocab = (
        "veteran return property household promise civic duty boundary",
        "campaign absence debt harvest tenancy creditor pressure census",
        "allocation mechanism patron petition document queue authority dependency",
        "family field tools produce shelter labor memory consequence",
        "contested interpretation agency coercion choice evidence attribution perspective",
        "commander reward network settlement obligation loyalty bargaining future",
        "reframe victory institution incentive access security citizenship power",
        "payoff answer opening promise causation consequence resolution meaning",
    )
    sections: list[str] = []
    repeated_sentence = "The same explanation repeats without new evidence example causation or payoff."
    for chapter_index, vocabulary in enumerate(chapter_vocab, 1):
        words = vocabulary.split()
        sentences = []
        sentence_limit = 30 if repeated else 19
        for sentence_index in range(1, sentence_limit):
            if repeated:
                sentence = repeated_sentence
            else:
                rotated = words[sentence_index % len(words):] + words[:sentence_index % len(words)]
                sentence = (
                    f"Step {chapter_index} detail {sentence_index} "
                    + " ".join(rotated)
                    + f" advances question evidence link {chapter_index}_{sentence_index}."
                )
            sentences.append(sentence)
        sections.append(f"## Evidence Step {chapter_index}\n" + " ".join(sentences))
    return "\n".join(sections) + "\n"


def write_contracts(project_dir: Path, contracts: dict[str, dict[str, Any]]) -> None:
    workflow = project_dir / "workflow"
    atomic_write_json(workflow / "depth_contract.json", contracts["depth"], fsync=True)
    atomic_write_json(workflow / "evidence_coverage_contract.json", contracts["evidence"], fsync=True)
    atomic_write_json(workflow / "source_diversity_contract.json", contracts["sources"], fsync=True)
    atomic_write_json(workflow / "retention_contract.json", contracts["retention"], fsync=True)


def build_high_depth_project(root: Path, *, repeated: bool = False) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    project_dir, manifest = create_fixture_project(root)
    select_content_format(project_dir, profile=HIGH_DEPTH_PROFILE)
    transition_project(project_dir, "RESEARCHING", clock=FIXED_CLOCK)
    write_research_pack(
        project_dir,
        "# Research Pack\n\nEight independent evidence applications support the causal package.\n",
        source_references=[f"source_{index:02d}" for index in range(1, 9)],
        clock=FIXED_CLOCK,
    )
    entries = []
    for index in range(1, 9):
        entries.append({
            "evidence_entry_id": f"evidence_{index:02d}",
            "claim_text": f"Documented causal claim {index} advances the historical explanation.",
            "claim_status": "VERIFIED",
            "claim_status_profile": "history_v1",
            "content_project_id": manifest["content_project_id"],
            "source_references": [{
                "reference_id": f"source_{index:02d}",
                "reference_type": "historical_source",
                "location": f"sources/source_{index:02d}.md",
            }],
            "allowed_wording": f"Documented causal claim {index} advances the explanation.",
            "prohibited_wording": [],
        })
    write_evidence_ledger(project_dir, entries, clock=FIXED_CLOCK)
    contracts = high_depth_contracts(manifest["content_project_id"])
    write_contracts(project_dir, contracts)
    transition_project(project_dir, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        project_dir,
        package_version="1.1.0",
        primary_title="Why Victory Changed Who People Followed",
        thumbnail_concept="A returning veteran faces a locked gate while an authority holds the document.",
        package_promise="Show why victory changed political dependency through a human causal chain.",
        first_15_second_proof="A returning veteran discovers that access to security is controlled by a patron.",
        demand_anchor="victory changed loyalty",
        approval_status="APPROVED",
        operator_id="operator_primary",
        clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    write_retention_outline(project_dir, "# Retention Outline\n\nEight linked chapters escalate to a supported reframe and payoff.\n")
    write_narration(project_dir, high_depth_narration(repeated=repeated), package=package)
    assert run_red_team(project_dir, forbidden_claim_statuses={"FALSE"}, operator_warning_override=True)["status"] == "PASS"
    finalize_content(project_dir, description="High-depth deterministic fixture.", hashtags=["#history"])
    return project_dir, manifest, package
