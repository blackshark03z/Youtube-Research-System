from __future__ import annotations

import re

from research_system.content_development.legacy import ui_server


def _css_rule(selector: str) -> str:
    match = re.search(
        rf"{re.escape(selector)}\s*\{{(?P<body>[^}}]+)\}}",
        ui_server.HTML_PAGE,
    )
    assert match is not None, f"Missing CSS rule for {selector}"
    return re.sub(r"\s+", " ", match.group("body")).strip()


def test_research_briefs_layout_uses_bounded_responsive_columns() -> None:
    shell = _css_rule(".app-shell")
    assert "max-width:1600px" in shell
    assert "grid-template-columns: minmax(240px, 300px) minmax(0, 1fr)" in shell

    navigation = _css_rule(".workspace-tabs")
    assert "repeat(auto-fit, minmax(120px, 1fr))" in navigation
    assert "repeat(5" not in navigation

    history = _css_rule("#researchBriefHistoryPanel")
    assert "repeat(auto-fit, minmax(min(100%, 360px), 1fr))" in history

    bounded_children = _css_rule(
        ".app-shell > *, .sidebar, .workspace, .workspace-view, "
        ".panel, .result, .stack, .card"
    )
    assert "min-width:0" in bounded_children


def test_research_brief_titles_and_statuses_keep_readable_wrapping() -> None:
    tabs = _css_rule(".workspace-tab")
    assert "word-break:normal" in tabs
    assert "overflow-wrap:normal" in tabs
    assert "white-space:normal" in tabs

    card_header = _css_rule(".workspace-block-header")
    assert "flex-wrap:wrap" in card_header
    assert "min-width:0" in card_header

    titles = _css_rule(
        "#researchBriefHistoryPanel .workspace-block-header strong"
    )
    assert "word-break:normal" in titles
    assert "overflow-wrap:normal" in titles

    statuses = _css_rule(
        "#researchBriefHistoryPanel .workspace-block-header .pill"
    )
    assert "white-space:nowrap" in statuses
    assert "word-break:normal" in statuses


def test_responsive_breakpoints_and_research_actions_remain_available() -> None:
    assert "@media (max-width: 980px)" in ui_server.HTML_PAGE
    assert ".app-shell { grid-template-columns:1fr; padding:14px; }" in (
        ui_server.HTML_PAGE
    )
    assert "@media (max-width: 860px)" in ui_server.HTML_PAGE
    assert ".workspace-tabs { grid-template-columns:1fr; }" in (
        ui_server.HTML_PAGE
    )

    for text in (
        "Create Research Brief",
        "View Brief",
        "Download Markdown",
        "Download JSON",
        'id="researchBriefObservationFile"',
        "/api/v2/research-briefs",
    ):
        assert text in ui_server.HTML_PAGE
