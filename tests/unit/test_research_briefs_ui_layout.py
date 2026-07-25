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
        "Overview",
        "Research Briefs",
        "Profiles",
        "Content Workflow",
        "Analytics",
        "Channel Settings",
        "Create Research Brief",
        "View Brief",
        "Continue to Content Workflow",
        "Download Markdown",
        "Download JSON",
        'id="researchBriefObservationFile"',
        "/api/v2/research-briefs",
        "continue-content-workflow",
    ):
        assert text in ui_server.HTML_PAGE


def test_shared_forms_cards_and_tables_are_bounded() -> None:
    form_controls = _css_rule(
        'input:not([type="checkbox"]):not([type="radio"]), select, textarea'
    )
    assert "min-width:0" in form_controls
    assert "width:100%" in form_controls

    binary_controls = _css_rule(
        'input[type="checkbox"], input[type="radio"]'
    )
    assert "width:auto" in binary_controls
    assert "height:auto" in binary_controls
    assert "flex:0 0 auto" in binary_controls

    mini_grid = _css_rule(".mini-grid")
    assert "minmax(min(100%, 260px), 1fr)" in mini_grid

    compact_table = _css_rule(".compact-table")
    assert "max-width:100%" in compact_table
    assert "overflow-x:auto" in compact_table


def test_profiles_selector_preserves_labels_and_humanizes_enums() -> None:
    selector_grid = _css_rule(".comparison-selector-grid")
    assert "minmax(min(100%, 280px), 1fr)" in selector_grid

    option = _css_rule(".comparison-option")
    assert "grid-template-columns:auto minmax(0, 1fr)" in option
    assert "min-height:0" in option

    assert '<label class="check comparison-option">' in ui_server.HTML_PAGE
    label_start = ui_server.HTML_PAGE.index(
        '<label class="check comparison-option">'
    )
    label_end = ui_server.HTML_PAGE.index("</label>", label_start)
    label_markup = ui_server.HTML_PAGE[label_start:label_end]
    assert 'type="checkbox"' in label_markup
    assert "comparison-option-body" in label_markup
    assert "comparison-option-title" in label_markup

    for raw_value, readable_value in (
        ("NOT_ELIGIBLE_FOR_NICHE_COMPARISON", "Not eligible for niche comparison"),
        (
            "NOT_ELIGIBLE_FOR_OPPORTUNITY_REVIEW",
            "Not eligible for opportunity review",
        ),
        ("MARKET_CANDIDATE", "Market candidate"),
        ("TOPIC_LEVEL", "Topic level"),
        ("SHORTLIST", "Shortlist"),
    ):
        assert f'{raw_value}: "{readable_value}"' in ui_server.HTML_PAGE

    assert "statusValues.map((value) => pill(value))" in ui_server.HTML_PAGE


def test_focus_and_mobile_action_rules_remain_explicit() -> None:
    assert ":focus-visible" in ui_server.HTML_PAGE
    assert "outline:3px solid #fdb022" in ui_server.HTML_PAGE
    notice_heading = _css_rule(".notice strong")
    assert "max-width:100%" in notice_heading
    assert "overflow-wrap:anywhere" in notice_heading
    assert (
        'friendlyStatusLabel(review && review.diagnostic ? review.diagnostic.code'
        in ui_server.HTML_PAGE
    )
    assert "@media (max-width: 640px)" in ui_server.HTML_PAGE
    assert ".check:not(.comparison-option)" in ui_server.HTML_PAGE
    assert ".row > button, .row > .action-link { width:100%; }" in (
        ui_server.HTML_PAGE
    )
