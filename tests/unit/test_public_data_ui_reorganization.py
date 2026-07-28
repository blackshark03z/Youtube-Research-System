from __future__ import annotations

from pathlib import Path

from research_system.content_development.legacy import ui_server
from research_system.public_data.bulk import CONFIRMATION_PHRASE
from research_system.public_data.ui import PUBLIC_DATA_PAGE


def test_public_data_navigation_exposes_all_owner_sections() -> None:
    for href, label in (
        ('href="/public-data"', "Overview"),
        ('href="/public-data/sources"', "Sources"),
        ('href="/public-data/collect"', "Collect Data"),
        ('href="/public-data/jobs"', "Jobs"),
        ('href="/public-data/datasets"', "Datasets &amp; Export"),
        ('href="/research-modes"', "Research Modes"),
        ('href="/public-data/settings"', "Settings"),
    ):
        assert href in PUBLIC_DATA_PAGE
        assert label in PUBLIC_DATA_PAGE
    assert "Back to Research workspace" in PUBLIC_DATA_PAGE
    assert "history.pushState" in PUBLIC_DATA_PAGE
    assert "popstate" in PUBLIC_DATA_PAGE


def test_overview_is_status_only_and_key_entry_is_settings_scoped() -> None:
    overview = PUBLIC_DATA_PAGE.split('<section id="section-overview"', 1)[1].split('<section id="section-sources"', 1)[0]
    settings = PUBLIC_DATA_PAGE.split('<section id="section-settings"', 1)[1]
    assert "apiKey" not in overview
    assert "YouTube Public API" in overview
    assert "Manage connection" in overview
    assert 'form id="connectionForm"' in settings
    assert 'type="password"' in settings
    assert "Never redisplay" not in PUBLIC_DATA_PAGE
    assert "A saved key is never redisplayed." in PUBLIC_DATA_PAGE


def test_sources_explain_registration_without_collection_or_volume_claims() -> None:
    assert "Save channel source" in PUBLIC_DATA_PAGE
    assert "Saves the channel for later collection. Does not collect videos." in PUBLIC_DATA_PAGE
    assert "Save market query" in PUBLIC_DATA_PAGE
    assert "No search snapshot is collected yet." in PUBLIC_DATA_PAGE
    assert "Search ordering is not search volume, demand, or market size." in PUBLIC_DATA_PAGE
    assert "search volume" in PUBLIC_DATA_PAGE


def test_collection_flow_hides_unselected_forms_and_preserves_confirmation() -> None:
    assert "Step 1 - Choose collection type" in PUBLIC_DATA_PAGE
    assert "One registered source" in PUBLIC_DATA_PAGE
    assert "Multiple channel URLs" in PUBLIC_DATA_PAGE
    assert "Market query snapshot" in PUBLIC_DATA_PAGE
    assert 'class="collection-panel active"' in PUBLIC_DATA_PAGE
    assert 'class="collection-panel"' in PUBLIC_DATA_PAGE
    assert "Check URL list" in PUBLIC_DATA_PAGE
    assert "Does not call YouTube or consume API quota." in PUBLIC_DATA_PAGE
    assert "Start bulk public collection" in PUBLIC_DATA_PAGE
    assert CONFIRMATION_PHRASE in PUBLIC_DATA_PAGE


def test_collection_confirmation_explains_side_effects_and_boundaries() -> None:
    for marker in (
        "call the official YouTube Data API",
        "create one collection job",
        "preserve counters and checkpoints",
        "publish an immutable PUBLIC dataset",
        "not collect transcripts, captions, media, analysis, or recommendations",
    ):
        assert marker in PUBLIC_DATA_PAGE


def test_threshold_language_is_inclusion_filter_and_missing_is_not_zero() -> None:
    assert "public viewCount &gt; 1000" in PUBLIC_DATA_PAGE
    assert "Exactly 1000 is excluded." in PUBLIC_DATA_PAGE
    assert "Missing or hidden view counts are unavailable, not zero." in PUBLIC_DATA_PAGE
    assert "inclusion filter, not a viral classification" in PUBLIC_DATA_PAGE


def test_jobs_use_friendly_status_and_collapsed_technical_details() -> None:
    for marker in (
        "friendlyStatusLabel",
        "Completed partially",
        "Needs attention",
        "Interrupted",
        "<summary>Technical details</summary>",
        "canonical_status=",
        "Historical interruption preserved for audit. It is not presented as an active blocking issue.",
        "Unavailable for this historical job",
    ):
        assert marker in PUBLIC_DATA_PAGE


def test_accepted_dataset_counts_and_actions_render_from_canonical_state() -> None:
    for marker in (
        "public_dataset:611d48bc7b06125b9a6e",
        "Public Research Dataset - Four Channels",
        "Candidate videos",
        "Full video records",
        "Filtered",
        "datasetCounts",
        "candidate_videos_resolved",
        "qualifying_videos_collected",
        "videos_filtered_below_view_threshold",
        "Download research pack",
        "Open in Research Modes",
    ):
        assert marker in PUBLIC_DATA_PAGE


def test_empty_states_and_disclosure_semantics_are_present() -> None:
    for marker in (
        "No public sources have been saved. Add a channel or market query to begin.",
        "No collection jobs yet. Choose a source and start a bounded collection.",
        "No public dataset has been published. Complete a collection before exporting.",
        "No research pack has been generated yet.",
        "<details",
        "<summary>Audit details</summary>",
    ):
        assert marker in PUBLIC_DATA_PAGE


def test_responsive_layout_and_local_table_scrollers_are_bounded() -> None:
    for marker in (
        "overflow-x:hidden",
        "grid-template-columns:minmax(0, 230px) minmax(0, 1fr)",
        "minmax(min(100%, 320px), 1fr)",
        ".data-nav { position:sticky",
        ".data-nav { position:static; overflow-x:auto; }",
        ".table-wrap { width:100%; overflow-x:auto;",
        "@media (max-width:900px)",
        "@media (max-width:640px)",
        "overflow-wrap:anywhere",
    ):
        assert marker in PUBLIC_DATA_PAGE


def test_public_data_bookmarks_are_served_by_same_page() -> None:
    source = Path(ui_server.__file__).read_text(encoding="utf-8")
    assert 'parsed.path == "/public-data" or parsed.path.startswith("/public-data/")' in source
    assert 'parsed.path == "/research-modes"' in source
