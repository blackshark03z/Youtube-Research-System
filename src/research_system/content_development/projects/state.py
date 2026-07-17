from __future__ import annotations


PROJECT_STATES = frozenset({
    "CREATED", "INPUTS_READY", "RESEARCHING", "PACKAGE_REVIEW", "WRITING",
    "RED_TEAM", "READY_FOR_HANDOFF", "BLOCKED", "ARCHIVED",
})

LEGAL_TRANSITIONS = {
    "CREATED": {"INPUTS_READY", "BLOCKED", "ARCHIVED"},
    "INPUTS_READY": {"RESEARCHING", "BLOCKED", "ARCHIVED"},
    "RESEARCHING": {"PACKAGE_REVIEW", "BLOCKED", "ARCHIVED"},
    "PACKAGE_REVIEW": {"WRITING", "BLOCKED", "ARCHIVED"},
    "WRITING": {"RED_TEAM", "BLOCKED", "ARCHIVED"},
    "RED_TEAM": {"READY_FOR_HANDOFF", "WRITING", "BLOCKED", "ARCHIVED"},
    "READY_FOR_HANDOFF": {"BLOCKED", "ARCHIVED"},
    "BLOCKED": {"CREATED", "INPUTS_READY", "RESEARCHING", "PACKAGE_REVIEW", "WRITING", "RED_TEAM", "ARCHIVED"},
    "ARCHIVED": set(),
}


def validate_transition(current: str, target: str, *, reason: str | None = None) -> None:
    if current not in PROJECT_STATES or target not in PROJECT_STATES:
        raise ValueError("unknown project state")
    if target not in LEGAL_TRANSITIONS[current]:
        raise ValueError(f"invalid project transition: {current} -> {target}")
    if target == "BLOCKED" and not (reason and reason.strip()):
        raise ValueError("BLOCKED transition requires a reason")
