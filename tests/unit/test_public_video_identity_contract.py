from __future__ import annotations

import json
from pathlib import Path

import pytest

from research_system.public_data.youtube_identity import (
    EXTERNAL_VIDEO_ID_TABLE_FIELDS,
    YOUTUBE_VIDEO_ID_PATTERN,
    validate_bulk_video_identity_state,
    validate_external_video_id_tables,
    validate_youtube_video_id,
)
from research_system.shared.identity.ids import validate_stable_id
from research_system.shared.schemas import SchemaRegistry
from research_system.shared.validation.policies import PolicyValidationError, validate_instance


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "video_id",
    (
        "-TlDl-C8l2o",
        "_TlDl-C8l2o",
        "TlDlC8l2oA-",
        "TlDlC8l2oA_",
        "abc123DEF45",
    ),
)
def test_exact_youtube_video_id_contract_accepts_valid_ascii_boundaries(video_id: str) -> None:
    assert validate_youtube_video_id(video_id) == video_id


@pytest.mark.parametrize(
    "video_id",
    (
        "abc123DEF4",
        "abc123DEF456",
        "abc.123DEF4",
        "abc:123DEF4",
        "abc/123DEF4",
        "abc 123DEF4",
        "abc123DEF4\u0131",
        "abc123DEF4\uff3f",
        "https://youtu.be/abc123DEF45",
    ),
)
def test_exact_youtube_video_id_contract_rejects_malformed_values(video_id: str) -> None:
    with pytest.raises(ValueError, match=r"\^\[A-Za-z0-9_-\]\{11\}\$"):
        validate_youtube_video_id(video_id)


def test_competitor_video_schema_uses_targeted_contract_and_stable_id_is_unchanged() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "1.0.0" / "competitor_video_record.schema.json").read_text(
            encoding="utf-8"
        )
    )
    assert schema["$defs"]["youtube_video_id"]["pattern"] == YOUTUBE_VIDEO_ID_PATTERN
    assert schema["properties"]["video_id"] == {"$ref": "#/$defs/youtube_video_id"}
    assert schema["$defs"]["stable_id"]["pattern"] == r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
    assert validate_stable_id("dataset:internal_001") == "dataset:internal_001"
    with pytest.raises(ValueError):
        validate_stable_id("-external001")


def test_all_public_external_video_id_tables_are_bound_to_one_contract() -> None:
    assert EXTERNAL_VIDEO_ID_TABLE_FIELDS == {
        "input_seeds.csv": ("canonical_video_id", False),
        "sources.csv": ("canonical_video_id", False),
        "videos.csv": ("video_id", True),
        "video_statistics_snapshots.csv": ("video_id", True),
        "playlist_items.csv": ("video_id", True),
    }
    leading = "-TlDl-C8l2o"
    tables = {
        "input_seeds.csv": (["canonical_video_id"], [{"canonical_video_id": leading}, {"canonical_video_id": ""}]),
        "sources.csv": (["canonical_video_id"], [{"canonical_video_id": leading}]),
        "videos.csv": (["video_id"], [{"video_id": leading}]),
        "video_statistics_snapshots.csv": (["video_id"], [{"video_id": leading}]),
        "playlist_items.csv": (["video_id"], [{"video_id": leading}]),
        "missing_data.csv": (
            ["resource_type", "resource_id"],
            [{"resource_type": "video", "resource_id": leading}],
        ),
    }
    validate_external_video_id_tables(
        tables,
        {"missing_rows": [{"resource_type": "video", "resource_id": leading}]},
    )


def test_bulk_checkpoint_video_identity_fields_use_the_same_contract() -> None:
    leading = "_TlDl-C8l2o"
    batch = {
        "rows": [{"canonical_video_id": leading}],
        "resolved_videos": {leading: {"id": leading}},
    }
    state = {
        "candidate_video_ids": [leading],
        "completed_resource_ids": [leading],
        "evaluated_videos": {leading: {"id": leading}},
        "video_relationships": {leading: ["DIRECT_VIDEO_SEED"]},
        "candidate_channel_ids": {leading: "UC" + "A" * 22},
        "playlist_item_rows": [{"video_id": leading}],
        "missing_rows": [{"resource_type": "video", "resource_id": leading}],
    }
    validate_bulk_video_identity_state(batch, state)
    state["evaluated_videos"] = {"bad.idvalue": {"id": "bad.idvalue"}}
    with pytest.raises(ValueError):
        validate_bulk_video_identity_state(batch, state)


def test_schema_accepts_leading_hyphen_and_rejects_dot_without_weakening_internal_ids() -> None:
    registry = SchemaRegistry(ROOT)
    base = {
        "schema_name": "competitor_video_record",
        "schema_version": "1.0.0",
        "created_at": "2026-07-27T12:00:00Z",
        "competitor_video_record_id": "public_video:0123456789abcdef0123",
        "video_id": "-TlDl-C8l2o",
        "youtube_channel_id": "UC" + "A" * 22,
        "title": "Public video",
        "published_at": "2025-01-02T03:04:05Z",
        "duration_seconds": 300,
        "public_metrics": {
            "views": 1001,
            "likes": 1,
            "comments": 0,
            "subscriber_count": None,
        },
        "thumbnail_reference": "public_thumbnail_metadata:0123456789abcdef0123",
        "collected_at": "2026-07-27T12:00:00Z",
        "raw_fields": {},
        "human_annotations": {},
        "ai_annotations": {},
    }
    validate_instance(registry, "competitor_video_record", base)
    base["video_id"] = "bad.idvalue"
    with pytest.raises(PolicyValidationError):
        validate_instance(registry, "competitor_video_record", base)
