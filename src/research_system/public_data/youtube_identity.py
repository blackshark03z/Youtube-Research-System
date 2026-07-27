from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping, Sequence
from typing import Any


YOUTUBE_VIDEO_ID_PATTERN = r"^[A-Za-z0-9_-]{11}$"
YOUTUBE_VIDEO_ID_SCHEMA = {
    "type": "string",
    "pattern": YOUTUBE_VIDEO_ID_PATTERN,
}
YOUTUBE_VIDEO_ID_RE = re.compile(YOUTUBE_VIDEO_ID_PATTERN, flags=re.ASCII)

# These are the Research-owned public-data tables that carry external YouTube
# video identities. False means an empty value is valid for non-video rows.
EXTERNAL_VIDEO_ID_TABLE_FIELDS = {
    "input_seeds.csv": ("canonical_video_id", False),
    "sources.csv": ("canonical_video_id", False),
    "videos.csv": ("video_id", True),
    "video_statistics_snapshots.csv": ("video_id", True),
    "playlist_items.csv": ("video_id", True),
}


def is_youtube_video_id(value: Any) -> bool:
    return isinstance(value, str) and YOUTUBE_VIDEO_ID_RE.fullmatch(value) is not None


def validate_youtube_video_id(value: Any, *, field: str = "video_id") -> str:
    if not is_youtube_video_id(value):
        raise ValueError(f"{field} must match {YOUTUBE_VIDEO_ID_PATTERN}")
    return value


def _validate_conditional_resource_id(row: Mapping[str, Any], *, context: str) -> None:
    resource_type = str(row.get("resource_type") or "").strip().lower()
    if resource_type in {"video", "youtube_video"}:
        validate_youtube_video_id(row.get("resource_id"), field=f"{context}.resource_id")


def validate_external_video_id_tables(
    tables: Mapping[str, tuple[Sequence[str], Sequence[Mapping[str, Any]]]],
    coverage: Mapping[str, Any],
) -> None:
    for table_name, (field_name, required) in EXTERNAL_VIDEO_ID_TABLE_FIELDS.items():
        table = tables.get(table_name)
        if table is None:
            continue
        for index, row in enumerate(table[1], start=1):
            value = row.get(field_name)
            if not required and (value is None or value == ""):
                continue
            validate_youtube_video_id(value, field=f"{table_name}[{index}].{field_name}")

    for table_name in ("missing_data.csv", "search_results.csv"):
        table = tables.get(table_name)
        if table is None:
            continue
        for index, row in enumerate(table[1], start=1):
            _validate_conditional_resource_id(row, context=f"{table_name}[{index}]")

    for index, row in enumerate(coverage.get("missing_rows") or [], start=1):
        if isinstance(row, Mapping):
            _validate_conditional_resource_id(row, context=f"coverage.missing_rows[{index}]")


def validate_external_video_id_files(files: Mapping[str, bytes]) -> None:
    for path, data in files.items():
        table_name = path.replace("\\", "/").rsplit("/", 1)[-1]
        if table_name not in EXTERNAL_VIDEO_ID_TABLE_FIELDS and table_name not in {
            "missing_data.csv",
            "search_results.csv",
        }:
            continue
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
        if table_name in EXTERNAL_VIDEO_ID_TABLE_FIELDS:
            field_name, required = EXTERNAL_VIDEO_ID_TABLE_FIELDS[table_name]
            for index, row in enumerate(rows, start=1):
                value = row.get(field_name)
                if not required and (value is None or value == ""):
                    continue
                validate_youtube_video_id(value, field=f"{path}[{index}].{field_name}")
        else:
            for index, row in enumerate(rows, start=1):
                _validate_conditional_resource_id(row, context=f"{path}[{index}]")


def validate_bulk_video_identity_state(
    batch: Mapping[str, Any],
    state: Mapping[str, Any],
) -> None:
    for index, row in enumerate(batch.get("rows") or [], start=1):
        value = row.get("canonical_video_id")
        if value:
            validate_youtube_video_id(value, field=f"batch.rows[{index}].canonical_video_id")

    for field_name in ("resolved_videos",):
        for video_id, item in (batch.get(field_name) or {}).items():
            validate_youtube_video_id(video_id, field=f"batch.{field_name}.key")
            if isinstance(item, Mapping) and item.get("id"):
                validate_youtube_video_id(item.get("id"), field=f"batch.{field_name}.{video_id}.id")

    for field_name in ("candidate_video_ids", "completed_resource_ids"):
        for index, video_id in enumerate(state.get(field_name) or [], start=1):
            validate_youtube_video_id(video_id, field=f"state.{field_name}[{index}]")

    for field_name in ("evaluated_videos", "video_relationships", "candidate_channel_ids"):
        for video_id, item in (state.get(field_name) or {}).items():
            validate_youtube_video_id(video_id, field=f"state.{field_name}.key")
            if field_name == "evaluated_videos" and isinstance(item, Mapping) and item.get("id"):
                validate_youtube_video_id(item.get("id"), field=f"state.{field_name}.{video_id}.id")

    for index, row in enumerate(state.get("playlist_item_rows") or [], start=1):
        validate_youtube_video_id(row.get("video_id"), field=f"state.playlist_item_rows[{index}].video_id")

    for index, row in enumerate(state.get("missing_rows") or [], start=1):
        if isinstance(row, Mapping):
            _validate_conditional_resource_id(row, context=f"state.missing_rows[{index}]")
