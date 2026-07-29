from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import parse_qs, unquote, urlsplit

from ..shared.identity.ids import deterministic_id, generated_run_id
from ..shared.storage.atomic import atomic_write_json
from .service import (
    CHANNEL_ID_RE,
    PUBLIC_API,
    BudgetExhausted,
    CollectionCancelled,
    PublicDataError,
    _BoundedClient,
    _channel_observation,
    _json,
    _public_stat,
    _video_observation,
    iso,
)
from .youtube_identity import (
    YOUTUBE_VIDEO_ID_RE,
    validate_bulk_video_identity_state,
)


MAX_BULK_INPUT_BYTES = 1_000_000
MAX_BULK_INPUT_ROWS = 500
MAX_BULK_LINE_LENGTH = 2_000
VIDEO_ID_RE = YOUTUBE_VIDEO_ID_RE
COMMON_CSV_HEADERS = {
    "url",
    "link",
    "youtube_url",
    "channel",
    "video",
    "source_url",
}
OFFICIAL_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
REDIRECT_QUERY_KEYS = {
    "continue",
    "destination",
    "next",
    "q",
    "redirect",
    "redirect_url",
    "target",
    "u",
    "url",
}
CONFIRMATION_PHRASE = "CONFIRM_BULK_PUBLIC_COLLECTION"
INPUT_SEED_FIELDS = [
    "input_row_number",
    "sanitized_original_input",
    "detected_input_type",
    "locally_normalized_identity",
    "canonical_source_type",
    "canonical_channel_id",
    "canonical_video_id",
    "resolution_status",
    "duplicate_of_row",
    "seed_collection_mode",
    "collection_status",
    "missing_or_failure_reason",
    "minimum_public_views",
    "public_view_count",
    "collected_at",
]


def _safe_original(value: Any) -> str:
    text = unicodedata.normalize("NFC", str(value or "")).strip()
    return "".join(character for character in text if character >= " " and character != "\x7f")[:MAX_BULK_LINE_LENGTH]


def _valid_percent_encoding(value: str) -> bool:
    return re.search(r"%(?![0-9A-Fa-f]{2})", value) is None


def _valid_handle(value: str) -> bool:
    if not value or len(value) > 100 or value.startswith(".") or value.endswith("."):
        return False
    return all(character.isalnum() or character in "._-" for character in value)


def _invalid(original: str, reason: str, row_number: int) -> dict[str, Any]:
    return {
        "input_row_number": row_number,
        "sanitized_original_input": original,
        "detected_input_type": "UNSUPPORTED",
        "locally_normalized_identity": "",
        "canonical_source_type": "",
        "canonical_channel_id": "",
        "canonical_video_id": "",
        "resolution_required": False,
        "validity_status": "INVALID" if reason != "UNSUPPORTED_INPUT" else "UNSUPPORTED",
        "invalid_or_unsupported_reason": reason,
        "local_duplicate_group": "",
        "duplicate_of_row": "",
        "resolution_status": "NOT_REQUESTED",
        "seed_collection_mode": "NOT_REQUESTED",
        "collection_status": "INVALID_INPUT" if reason != "UNSUPPORTED_INPUT" else "UNSUPPORTED",
        "missing_or_failure_reason": reason,
    }


def parse_public_seed(value: Any, row_number: int) -> dict[str, Any]:
    raw = unicodedata.normalize("NFC", str(value or "")).strip()
    if len(raw) > MAX_BULK_LINE_LENGTH:
        return _invalid(_safe_original(raw), "INPUT_LINE_TOO_LONG", row_number)
    original = _safe_original(raw)
    if not original:
        return _invalid(original, "EMPTY_INPUT", row_number)
    if any(character in original for character in '<>"\'') or not _valid_percent_encoding(original):
        return _invalid(original, "UNSAFE_OR_MALFORMED_INPUT", row_number)

    detected_type = ""
    identity = ""
    channel_id = ""
    video_id = ""
    handle = ""

    if CHANNEL_ID_RE.fullmatch(original):
        detected_type, identity, channel_id = "CHANNEL_ID", original, original
    elif original.startswith("@"):
        decoded = unquote(original[1:])
        if not _valid_handle(decoded):
            return _invalid(original, "INVALID_CHANNEL_HANDLE", row_number)
        detected_type, identity, handle = "CHANNEL_HANDLE", f"@{decoded}", decoded
    elif VIDEO_ID_RE.fullmatch(original):
        detected_type, identity, video_id = "VIDEO_ID", original, original
    elif "://" in original:
        try:
            parsed = urlsplit(original)
            port = parsed.port
        except (TypeError, ValueError):
            return _invalid(original, "MALFORMED_URL", row_number)
        if parsed.scheme != "https":
            return _invalid(original, "HTTPS_REQUIRED", row_number)
        if parsed.username or parsed.password or port is not None:
            return _invalid(original, "URL_AUTHORITY_NOT_ALLOWED", row_number)
        if parsed.fragment:
            return _invalid(original, "URL_FRAGMENT_NOT_ALLOWED", row_number)
        try:
            host = (parsed.hostname or "").encode("ascii").decode("ascii").lower()
        except UnicodeError:
            return _invalid(original, "UNSAFE_HOSTNAME", row_number)
        if host not in OFFICIAL_HOSTS:
            return _invalid(original, "UNSUPPORTED_HOST", row_number)
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=False)
        if any(key.casefold() in REDIRECT_QUERY_KEYS for key in query):
            return _invalid(original, "REDIRECT_PARAMETER_NOT_ALLOWED", row_number)
        parts = [part for part in parsed.path.split("/") if part]
        if host == "youtu.be":
            if len(parts) != 1 or not VIDEO_ID_RE.fullmatch(parts[0]):
                return _invalid(original, "UNSUPPORTED_YOUTUBE_PATH", row_number)
            detected_type, identity, video_id = "VIDEO_URL", parts[0], parts[0]
        elif len(parts) == 2 and parts[0] == "channel" and CHANNEL_ID_RE.fullmatch(parts[1]):
            if parsed.query:
                return _invalid(original, "CHANNEL_QUERY_NOT_ALLOWED", row_number)
            detected_type, identity, channel_id = "CHANNEL_URL", parts[1], parts[1]
        elif parts and parts[0].startswith("@") and len(parts) in {1, 2}:
            if len(parts) == 2 and parts[1] != "videos":
                return _invalid(original, "UNSUPPORTED_YOUTUBE_PATH", row_number)
            if parsed.query:
                return _invalid(original, "CHANNEL_QUERY_NOT_ALLOWED", row_number)
            decoded = unquote(parts[0][1:])
            if not _valid_handle(decoded):
                return _invalid(original, "INVALID_CHANNEL_HANDLE", row_number)
            detected_type, identity, handle = "CHANNEL_HANDLE_URL", f"@{decoded}", decoded
        elif parts == ["watch"]:
            values = query.get("v", [])
            if len(values) != 1 or not VIDEO_ID_RE.fullmatch(values[0]):
                return _invalid(original, "INVALID_VIDEO_ID", row_number)
            detected_type, identity, video_id = "VIDEO_URL", values[0], values[0]
        elif len(parts) == 2 and parts[0] == "shorts" and VIDEO_ID_RE.fullmatch(parts[1]):
            detected_type, identity, video_id = "SHORTS_URL", parts[1], parts[1]
        else:
            return _invalid(original, "UNSUPPORTED_YOUTUBE_PATH", row_number)
    else:
        return _invalid(original, "UNSUPPORTED_INPUT", row_number)

    canonical_type = "CHANNEL" if channel_id or handle else "VIDEO"
    local_key = f"channel:{channel_id or handle.casefold()}" if canonical_type == "CHANNEL" else f"video:{video_id}"
    return {
        "input_row_number": row_number,
        "sanitized_original_input": original,
        "detected_input_type": detected_type,
        "locally_normalized_identity": identity,
        "canonical_source_type": canonical_type,
        "canonical_channel_id": channel_id,
        "canonical_video_id": video_id,
        "channel_handle": handle,
        "resolution_required": True,
        "validity_status": "VALID",
        "invalid_or_unsupported_reason": "",
        "local_duplicate_group": local_key,
        "duplicate_of_row": "",
        "resolution_status": "PENDING",
        "seed_collection_mode": "CHANNEL_CATALOG" if canonical_type == "CHANNEL" else "DIRECT_VIDEO_SEED",
        "collection_status": "NOT_REQUESTED",
        "missing_or_failure_reason": "",
    }


def _decode_bulk_input(payload: Mapping[str, Any]) -> tuple[list[tuple[int, Any]], str, str | None]:
    text = payload.get("input_text")
    if not isinstance(text, str):
        raise PublicDataError("BULK_INPUT_INVALID", "Bulk input must be UTF-8 text.")
    if len(text.encode("utf-8")) > MAX_BULK_INPUT_BYTES:
        raise PublicDataError("BULK_INPUT_TOO_LARGE", "Bulk input exceeds the maximum file size.")
    mode = str(payload.get("input_format") or "TEXT").strip().upper()
    if mode not in {"TEXT", "TXT", "CSV"}:
        raise PublicDataError("BULK_INPUT_FORMAT_UNSUPPORTED", "Bulk input format must be TEXT, TXT, or CSV.")
    if mode != "CSV":
        rows = [(number, value) for number, value in enumerate(text.splitlines(), 1) if value.strip()]
        if len(rows) > MAX_BULK_INPUT_ROWS:
            raise PublicDataError("BULK_INPUT_ROW_LIMIT", "Bulk input exceeds the maximum row count.")
        return rows, mode, None

    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        records: list[tuple[int, list[str]]] = []
        previous_line = 0
        for record in reader:
            start_line = previous_line + 1
            previous_line = reader.line_num
            records.append((start_line, record))
    except (csv.Error, UnicodeError) as exc:
        raise PublicDataError("BULK_CSV_MALFORMED", "The CSV file is malformed.") from exc
    if not records:
        raise PublicDataError("BULK_INPUT_EMPTY", "Bulk input contains no rows.")
    headers = [unicodedata.normalize("NFC", value).strip() for value in records[0][1]]
    if not headers or any(not header for header in headers):
        raise PublicDataError("BULK_CSV_HEADER_INVALID", "CSV headers must be non-empty.")
    requested = payload.get("csv_column")
    if requested not in (None, ""):
        requested_text = str(requested)
        if requested_text.isdigit():
            column_index = int(requested_text)
            if column_index >= len(headers):
                raise PublicDataError("BULK_CSV_COLUMN_INVALID", "The selected CSV column does not exist.")
        else:
            matches = [index for index, header in enumerate(headers) if header == requested_text]
            if len(matches) != 1:
                raise PublicDataError("BULK_CSV_COLUMN_INVALID", "The selected CSV column is ambiguous or missing.")
            column_index = matches[0]
    else:
        matches = [index for index, header in enumerate(headers) if header.casefold() in COMMON_CSV_HEADERS]
        if len(matches) != 1:
            raise PublicDataError("BULK_CSV_COLUMN_REQUIRED", "Select the CSV URL or identity column.")
        column_index = matches[0]
    rows: list[tuple[int, Any]] = []
    for row_number, record in records[1:]:
        if len(record) != len(headers):
            raise PublicDataError("BULK_CSV_MALFORMED", "A CSV row does not match the header width.")
        if str(record[column_index]).strip():
            rows.append((row_number, record[column_index]))
    if len(rows) > MAX_BULK_INPUT_ROWS:
        raise PublicDataError("BULK_INPUT_ROW_LIMIT", "Bulk input exceeds the maximum row count.")
    return rows, mode, headers[column_index]


def _batch_totals(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    return {
        "total_rows": len(rows),
        "candidate_channels": sum(1 for row in rows if row.get("validity_status") == "VALID" and row.get("canonical_source_type") == "CHANNEL"),
        "candidate_videos": sum(1 for row in rows if row.get("validity_status") == "VALID" and row.get("canonical_source_type") == "VIDEO"),
        "duplicates": sum(1 for row in rows if row.get("duplicate_of_row")),
        "invalid_rows": sum(1 for row in rows if row.get("validity_status") == "INVALID"),
        "unsupported_rows": sum(1 for row in rows if row.get("validity_status") == "UNSUPPORTED"),
        "rows_requiring_official_resolution": sum(1 for row in rows if row.get("resolution_required") and not row.get("duplicate_of_row")),
    }


def _chunks(values: Sequence[str], size: int = 50) -> list[list[str]]:
    return [list(values[index:index + size]) for index in range(0, len(values), size)]


class BulkPublicDataService:
    def __init__(self, manager: Any):
        self.manager = manager
        self.root = manager.root / "bulk_batches"

    def _path(self, batch_id: str) -> Path:
        if not re.fullmatch(r"run_bulk_seed_batch_[A-Za-z0-9_]+", batch_id):
            raise PublicDataError("BULK_BATCH_NOT_FOUND", "The bulk input batch was not found.", 404)
        return self.root / f"{batch_id}.json"

    def _read(self, batch_id: str) -> dict[str, Any]:
        batch = _json(self._path(batch_id), {})
        if not batch:
            raise PublicDataError("BULK_BATCH_NOT_FOUND", "The bulk input batch was not found.", 404)
        return batch

    def _write(self, batch: Mapping[str, Any]) -> None:
        atomic_write_json(self._path(str(batch["batch_id"])), dict(batch))

    def list_batches(self) -> list[dict[str, Any]]:
        if not self.root.exists():
            return []
        return [_json(path, {}) for path in sorted(self.root.glob("run_bulk_seed_batch_*.json"))]

    def detail(self, batch_id: str) -> dict[str, Any]:
        return self._read(batch_id)

    def preview(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        source_rows, input_format, csv_column = _decode_bulk_input(payload)
        if not source_rows:
            raise PublicDataError("BULK_INPUT_EMPTY", "Bulk input contains no non-empty rows.")
        rows = [parse_public_seed(value, row_number) for row_number, value in source_rows]
        first_by_key: dict[str, int] = {}
        for row in rows:
            key = str(row.get("local_duplicate_group") or "")
            if not key or row.get("validity_status") != "VALID":
                continue
            if key in first_by_key:
                row["duplicate_of_row"] = first_by_key[key]
                row["collection_status"] = "DUPLICATE"
            else:
                first_by_key[key] = int(row["input_row_number"])
        now = self.manager.clock()
        batch_id = generated_run_id("bulk_seed_batch", now)
        batch = {
            "schema_name": "bulk_public_seed_batch",
            "schema_version": "1.0.0",
            "batch_id": batch_id,
            "status": "LOCAL_PREVIEW",
            "input_format": input_format,
            "csv_column": csv_column,
            "created_at": iso(now),
            "updated_at": iso(now),
            "rows": rows,
            "totals": _batch_totals(rows),
            "resolution": {
                "status": "NOT_REQUESTED",
                "official_request_count": 0,
                "quota_units": 0,
                "retry_count": 0,
                "channel_resolutions": 0,
                "video_resolutions": 0,
            },
            "resolved_channels": {},
            "resolved_videos": {},
            "confirmation": None,
            "collection_state": None,
            "collection_job_id": None,
            "dataset_id": None,
        }
        self._write(batch)
        return batch

    def _save_resolution_progress(self, batch: dict[str, Any], api: _BoundedClient, phase: str) -> None:
        batch["resolution"].update({
            "status": phase,
            "official_request_count": api.requests,
            "quota_units": api.quota_units,
            "retry_count": api.retries,
        })
        batch["updated_at"] = iso(self.manager.clock())
        self._write(batch)

    def resolve(self, batch_id: str, *, request_budget: int = 25, client: Any | None = None) -> dict[str, Any]:
        batch = self._read(batch_id)
        if batch["status"] == "RESOLVED":
            return batch
        if batch["status"] != "LOCAL_PREVIEW":
            raise PublicDataError("BULK_BATCH_STATE_INVALID", "Only a local preview can be resolved.", 409)
        try:
            budget = int(request_budget)
        except (TypeError, ValueError) as exc:
            raise PublicDataError("BULK_RESOLUTION_LIMIT_INVALID", "Resolution request budget must be a whole number.") from exc
        if not 1 <= budget <= 100:
            raise PublicDataError("BULK_RESOLUTION_LIMIT_INVALID", "Resolution request budget must be between 1 and 100.")
        batch["status"] = "RESOLVING"
        batch["resolution"]["status"] = "RESOLVING"
        batch["resolution"]["request_budget"] = budget
        self._write(batch)
        api = _BoundedClient(
            self.manager._client(client),
            budget,
            progress_callback=lambda resource, params, response, bounded, **info: self._save_resolution_progress(
                batch, bounded, "RESOLVING" if info.get("request_succeeded") else "REQUEST_FAILED"
            ),
        )
        try:
            channel_ids = sorted({
                str(row["canonical_channel_id"])
                for row in batch["rows"]
                if row.get("validity_status") == "VALID"
                and not row.get("duplicate_of_row")
                and row.get("canonical_channel_id")
            })
            for group in _chunks(channel_ids):
                response = api.get("channels", part="snippet,statistics,contentDetails", id=",".join(group), maxResults=len(group))
                for item in response.get("items", []):
                    if isinstance(item, Mapping) and item.get("id"):
                        batch["resolved_channels"][str(item["id"])] = dict(item)
            handles = sorted({
                str(row["channel_handle"])
                for row in batch["rows"]
                if row.get("validity_status") == "VALID"
                and not row.get("duplicate_of_row")
                and row.get("channel_handle")
            })
            for handle in handles:
                response = api.get("channels", part="snippet,statistics,contentDetails", forHandle=handle, maxResults=1)
                items = [item for item in response.get("items", []) if isinstance(item, Mapping) and item.get("id")]
                if items:
                    batch["resolved_channels"][str(items[0]["id"])] = dict(items[0])
                    for row in batch["rows"]:
                        if row.get("channel_handle") == handle:
                            row["canonical_channel_id"] = str(items[0]["id"])
            video_ids = sorted({
                str(row["canonical_video_id"])
                for row in batch["rows"]
                if row.get("validity_status") == "VALID"
                and not row.get("duplicate_of_row")
                and row.get("canonical_video_id")
            })
            for group in _chunks(video_ids):
                response = api.get("videos", part="snippet,statistics,contentDetails,status", id=",".join(group), maxResults=len(group))
                for item in response.get("items", []):
                    if isinstance(item, Mapping) and item.get("id"):
                        batch["resolved_videos"][str(item["id"])] = dict(item)
            owner_channel_ids = sorted({
                str(item.get("snippet", {}).get("channelId") or "")
                for item in batch["resolved_videos"].values()
                if str(item.get("snippet", {}).get("channelId") or "")
            } - set(batch["resolved_channels"]))
            for group in _chunks(owner_channel_ids):
                response = api.get("channels", part="snippet,statistics,contentDetails", id=",".join(group), maxResults=len(group))
                for item in response.get("items", []):
                    if isinstance(item, Mapping) and item.get("id"):
                        batch["resolved_channels"][str(item["id"])] = dict(item)

            first_canonical: dict[str, int] = {}
            channel_resolutions = 0
            video_resolutions = 0
            for row in batch["rows"]:
                if row.get("validity_status") != "VALID":
                    continue
                if row.get("duplicate_of_row"):
                    row["resolution_status"] = "DUPLICATE"
                    continue
                if row["canonical_source_type"] == "CHANNEL":
                    channel_id = str(row.get("canonical_channel_id") or "")
                    item = batch["resolved_channels"].get(channel_id)
                    if item:
                        row["resolution_status"] = "AVAILABLE"
                        row["owner_readable_title"] = str(item.get("snippet", {}).get("title") or "")
                        channel_resolutions += 1
                        key = f"channel:{channel_id}"
                    else:
                        row["resolution_status"] = "UNAVAILABLE"
                        row["missing_or_failure_reason"] = "CHANNEL_UNAVAILABLE"
                        key = ""
                else:
                    video_id = str(row.get("canonical_video_id") or "")
                    item = batch["resolved_videos"].get(video_id)
                    if item:
                        row["resolution_status"] = "AVAILABLE"
                        row["owner_readable_title"] = str(item.get("snippet", {}).get("title") or "")
                        row["canonical_channel_id"] = str(item.get("snippet", {}).get("channelId") or "")
                        video_resolutions += 1
                        key = f"video:{video_id}"
                    else:
                        row["resolution_status"] = "UNAVAILABLE"
                        row["missing_or_failure_reason"] = "VIDEO_UNAVAILABLE"
                        key = ""
                if key:
                    if key in first_canonical:
                        row["duplicate_of_row"] = first_canonical[key]
                        row["resolution_status"] = "DUPLICATE"
                        row["collection_status"] = "DUPLICATE"
                    else:
                        first_canonical[key] = int(row["input_row_number"])
            canonical_channels = {
                str(row["canonical_channel_id"])
                for row in batch["rows"]
                if row.get("canonical_source_type") == "CHANNEL" and row.get("resolution_status") == "AVAILABLE"
            }
            canonical_videos = {
                str(row["canonical_video_id"])
                for row in batch["rows"]
                if row.get("canonical_source_type") == "VIDEO" and row.get("resolution_status") == "AVAILABLE"
            }
            batch["resolution"].update({
                "status": "RESOLVED",
                "official_request_count": api.requests,
                "quota_units": api.quota_units,
                "retry_count": api.retries,
                "channel_resolutions": channel_resolutions,
                "video_resolutions": video_resolutions,
                "canonical_channel_count": len(canonical_channels),
                "canonical_direct_video_count": len(canonical_videos),
                "estimated_collection_request_maximum": len(canonical_channels) * 2,
            })
            batch["status"] = "RESOLVED"
            batch["updated_at"] = iso(self.manager.clock())
            batch["totals"] = _batch_totals(batch["rows"])
            self._write(batch)
            return batch
        except Exception as exc:
            batch["status"] = "RESOLUTION_FAILED"
            batch["resolution"]["status"] = "FAILED"
            batch["resolution"]["failure_code"] = (
                exc.code if isinstance(exc, PublicDataError) else "BULK_RESOLUTION_FAILED"
            )
            batch["resolution"]["failure_summary"] = "Official identity resolution failed safely."
            batch["updated_at"] = iso(self.manager.clock())
            self._write(batch)
            if isinstance(exc, PublicDataError):
                raise
            if isinstance(exc, BudgetExhausted):
                raise PublicDataError("BULK_RESOLUTION_BUDGET_EXHAUSTED", "The resolution request budget was reached.", 409) from exc
            raise PublicDataError("BULK_RESOLUTION_FAILED", "Official identity resolution failed safely.", 502) from exc
        finally:
            self.manager._record_connection_usage(api)

    def _checkpoint(
        self,
        batch: dict[str, Any],
        job: dict[str, Any],
        state: dict[str, Any],
    ) -> None:
        confirmation = dict(batch["confirmation"])
        payload = {
            "schema_name": "bulk_public_collection_checkpoint",
            "schema_version": "1.0.0",
            "job_id": job["job_id"],
            "source_id": job["source_id"],
            "source_mode": "BULK_URL_SEED",
            "batch_id": batch["batch_id"],
            "request_budget": confirmation["request_budget"],
            "max_pages": confirmation["max_pages"],
            "max_results": confirmation["catalog_limit"],
            "catalog_limit": confirmation["catalog_limit"],
            "include_playlists": confirmation["include_playlists"],
            "minimum_public_views_enabled": confirmation["minimum_public_views_enabled"],
            "minimum_public_views": confirmation["minimum_public_views"],
            "phase": state["phase"],
            "next_page_token": state.get("next_page_token"),
            "completed_page_marker": state.get("completed_page_marker"),
            "completed_resource_ids": sorted(set(state.get("completed_resource_ids", []))),
            "completed_channel_ids": sorted(set(state.get("completed_channel_ids", []))),
            "evaluated_video_ids": sorted(state.get("evaluated_videos", {})),
            "resource_counts": dict(state["counters"]),
            "per_channel_results": list(state.get("per_channel_results") or []),
            "official_request_count": state["official_request_count"],
            "retry_count": state["retry_count"],
            "quota_units": state["quota_units"],
            "pages": state["pages"],
            "request_budget_remaining": max(
                0,
                confirmation["request_budget"] - state["official_request_count"],
            ),
            "snapshot_timestamp": state["snapshot_timestamp"],
            "parent_dataset_id": None,
            "resume_authorized": True,
        }
        atomic_write_json(self.manager._checkpoint_path(job["job_id"]), payload)

    def _persist_collection(
        self,
        batch: dict[str, Any],
        job: dict[str, Any],
        state: dict[str, Any],
        *,
        checkpoint: bool = True,
    ) -> None:
        per_channel_results = self._per_channel_results(batch, state)
        state["per_channel_results"] = per_channel_results
        now = iso(self.manager.clock())
        job.update({
            "phase": state["phase"],
            "updated_at": now,
            "official_request_count": state["official_request_count"],
            "quota_units": state["quota_units"],
            "retry_count": state["retry_count"],
            "pages": state["pages"],
            "resource_counts": dict(state["counters"]),
            "per_channel_results": per_channel_results,
            "checkpoint_available": checkpoint,
            "resumable": checkpoint,
            "counter_history_complete": True,
        })
        batch["collection_state"] = state
        batch["updated_at"] = now
        self._write(batch)
        if checkpoint:
            self._checkpoint(batch, job, state)
        self.manager._write_job(job)

    def _collection_progress(
        self,
        batch: dict[str, Any],
        job: dict[str, Any],
        state: dict[str, Any],
        api: _BoundedClient,
        resource: str,
        response: Mapping[str, Any] | None,
        *,
        request_succeeded: bool,
        retry_scheduled: bool = False,
        **_: Any,
    ) -> None:
        state["official_request_count"] = api.requests
        state["quota_units"] = api.quota_units
        state["retry_count"] = api.retries
        state["phase"] = "RETRY_SCHEDULED" if retry_scheduled else {
            "playlistItems": "CATALOG_PAGE",
            "videos": "VIDEO_STATISTICS",
            "playlists": "PLAYLIST_METADATA",
        }.get(resource, "REQUESTING") if request_succeeded else "REQUEST_FAILED"
        if request_succeeded and isinstance(response, Mapping):
            state["next_page_token"] = response.get("nextPageToken")
        self._persist_collection(batch, job, state)

    @staticmethod
    def _channel_seed_ids(batch: Mapping[str, Any]) -> list[str]:
        return sorted({
            str(row.get("canonical_channel_id") or "")
            for row in batch["rows"]
            if row.get("canonical_source_type") == "CHANNEL"
            and row.get("resolution_status") == "AVAILABLE"
            and not row.get("duplicate_of_row")
            and row.get("canonical_channel_id")
        })

    @staticmethod
    def _direct_video_ids(batch: Mapping[str, Any]) -> list[str]:
        return sorted({
            str(row.get("canonical_video_id") or "")
            for row in batch["rows"]
            if row.get("canonical_source_type") == "VIDEO"
            and row.get("resolution_status") == "AVAILABLE"
            and not row.get("duplicate_of_row")
            and row.get("canonical_video_id")
        })

    def _per_channel_results(
        self,
        batch: Mapping[str, Any],
        state: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        confirmation = batch.get("confirmation") or {}
        threshold_enabled = bool(confirmation.get("minimum_public_views_enabled"))
        threshold = confirmation.get("minimum_public_views")
        evaluated = state.get("evaluated_videos") or {}
        explicit_owners = state.get("candidate_channel_ids") or {}
        completed_channels = set(state.get("completed_channel_ids") or [])
        results = []
        for channel_id in self._channel_seed_ids(batch):
            channel = (batch.get("resolved_channels") or {}).get(channel_id) or {}
            channel_items = []
            for video_id, item in evaluated.items():
                owner_channel_id = str(
                    explicit_owners.get(video_id)
                    or (item.get("snippet") or {}).get("channelId")
                    or ""
                )
                if owner_channel_id == channel_id:
                    channel_items.append(item)
            qualifying = 0
            filtered = 0
            unavailable = 0
            deleted_private = 0
            for item in channel_items:
                if item.get("_unavailable"):
                    unavailable += 1
                    deleted_private += 1
                    continue
                view_count = _public_stat(item.get("statistics", {}), "viewCount")
                if view_count is None:
                    unavailable += 1
                elif threshold_enabled and view_count <= threshold:
                    filtered += 1
                else:
                    qualifying += 1
            complete = channel_id in completed_channels
            results.append({
                "channel_title": str(
                    (channel.get("snippet") or {}).get("title")
                    or f"Channel {channel_id[-6:]}"
                ),
                "canonical_channel_id": channel_id,
                "candidate_videos": len(channel_items),
                "qualifying_videos": qualifying,
                "filtered_below_threshold_videos": filtered,
                "unavailable_view_counts": unavailable,
                "deleted_private_unavailable": deleted_private,
                "channel_phase": "COMPLETE" if complete else str(state.get("phase") or "UNAVAILABLE"),
                "completion_state": "COMPLETED" if complete else "INCOMPLETE",
            })
        return results

    def _confirmed_settings(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        if str(payload.get("confirmation") or "") != CONFIRMATION_PHRASE:
            raise PublicDataError(
                "BULK_COLLECTION_CONFIRMATION_REQUIRED",
                f"Type {CONFIRMATION_PHRASE} to start the bounded collection.",
                409,
            )
        catalog_value = str(payload.get("catalog_limit") or "25").strip().upper()
        if catalog_value not in {"25", "50", "100", "ALL"}:
            raise PublicDataError("BULK_COLLECTION_LIMIT_INVALID", "Catalog limit must be 25, 50, 100, or ALL.")
        try:
            request_budget = int(payload.get("request_budget") or 20)
            max_pages = int(payload.get("max_pages") or (50 if catalog_value == "ALL" else math.ceil(int(catalog_value) / 50)))
        except (TypeError, ValueError) as exc:
            raise PublicDataError("BULK_COLLECTION_LIMIT_INVALID", "Collection limits must be whole numbers.") from exc
        if not 1 <= request_budget <= 100 or not 1 <= max_pages <= 50:
            raise PublicDataError("BULK_COLLECTION_LIMIT_INVALID", "Collection limits are outside the bounded range.")
        threshold_enabled = bool(payload.get("minimum_public_views_enabled", True))
        threshold_value: int | None
        if threshold_enabled:
            try:
                threshold_value = int(payload.get("minimum_public_views", 1000))
            except (TypeError, ValueError) as exc:
                raise PublicDataError("BULK_VIEW_THRESHOLD_INVALID", "Minimum public views must be a whole number.") from exc
            if not 0 <= threshold_value <= 10**15:
                raise PublicDataError("BULK_VIEW_THRESHOLD_INVALID", "Minimum public views is outside the supported range.")
        else:
            threshold_value = None
        return {
            "catalog_limit": catalog_value,
            "max_pages": max_pages,
            "include_playlists": bool(payload.get("include_playlists", False)),
            "request_budget": request_budget,
            "minimum_public_views_enabled": threshold_enabled,
            "minimum_public_views": threshold_value,
            "comparison_rule": "public viewCount > minimum_public_views" if threshold_enabled else "DISABLED",
            "confirmed_at": iso(self.manager.clock()),
        }

    def _new_job(self, batch: dict[str, Any], confirmation: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        now = self.manager.clock()
        job_id = generated_run_id("bulk_public_collection", now)
        invalid_count = sum(1 for row in batch["rows"] if row.get("validity_status") != "VALID")
        duplicate_count = sum(1 for row in batch["rows"] if row.get("duplicate_of_row"))
        counters = {
            "logical_batch_operations": 1,
            "channel_resolutions": int(batch["resolution"].get("channel_resolutions") or 0),
            "video_resolutions": int(batch["resolution"].get("video_resolutions") or 0),
            "channels_collected": 0,
            "direct_videos_collected": 0,
            "catalog_videos_collected": 0,
            "duplicate_resources_skipped": duplicate_count,
            "unavailable_resources": 0,
            "private_deleted_resources": 0,
            "hidden_public_statistics": 0,
            "invalid_inputs": invalid_count,
            "candidate_videos_resolved": len(self._direct_video_ids(batch)),
            "qualifying_videos_collected": 0,
            "videos_filtered_below_view_threshold": 0,
            "videos_with_unavailable_view_count": 0,
        }
        state = {
            "phase": "CONFIRMED",
            "official_request_count": 0,
            "quota_units": 0,
            "retry_count": 0,
            "pages": 0,
            "next_page_token": None,
            "completed_page_marker": None,
            "completed_resource_ids": [],
            "completed_channel_ids": [],
            "candidate_video_ids": [],
            "candidate_channel_ids": {},
            "video_relationships": {},
            "evaluated_videos": {},
            "playlist_rows": [],
            "playlist_item_rows": [],
            "missing_rows": [],
            "counters": counters,
            "snapshot_timestamp": iso(now),
        }
        job = {
            "job_id": job_id,
            "source_id": f"bulk_batch:{batch['batch_id']}",
            "source_label": f"Bulk URL Import {batch['batch_id'][-8:]}",
            "source_mode": "BULK_URL_SEED",
            "collection_type": "BULK_PUBLIC_URL_SEED",
            "batch_id": batch["batch_id"],
            "status": "RUNNING",
            "phase": "CONFIRMED",
            "request_budget": confirmation["request_budget"],
            "max_pages": confirmation["max_pages"],
            "max_results": confirmation["catalog_limit"],
            "official_request_count": 0,
            "quota_units": 0,
            "retry_count": 0,
            "pages": 0,
            "resource_counts": dict(counters),
            "per_channel_results": [],
            "started_at": iso(now),
            "updated_at": iso(now),
            "completed_at": None,
            "checkpoint_available": True,
            "resumable": True,
            "counter_history_complete": True,
            "result_dataset_id": None,
            "failure_code": None,
            "failure_summary": "",
            "diagnostic_id": None,
            "confirmation": dict(confirmation),
            "audit_history": [{"event": "BULK_COLLECTION_CONFIRMED", "status": "RUNNING", "at": iso(now)}],
        }
        return job, state

    def _register_channel_sources(self, batch: Mapping[str, Any]) -> None:
        existing = {
            item.get("canonical_channel_id")
            for item in self.manager.list_sources()
            if item.get("source_mode") == "CHANNEL"
        }
        for channel_id in self._channel_seed_ids(batch):
            if channel_id in existing:
                continue
            item = batch["resolved_channels"].get(channel_id, {})
            label = str(item.get("snippet", {}).get("title") or f"Channel {channel_id[-6:]}")
            self.manager.register_source({
                "source_mode": "CHANNEL",
                "label": label,
                "channel": channel_id,
            })
            existing.add(channel_id)

    def collect(
        self,
        batch_id: str,
        payload: Mapping[str, Any] | None = None,
        *,
        client: Any | None = None,
        resume_job: Mapping[str, Any] | None = None,
        plan_lineage: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        batch = self._read(batch_id)
        payload = payload or {}
        if resume_job is None:
            if batch["status"] != "RESOLVED":
                raise PublicDataError("BULK_BATCH_STATE_INVALID", "Resolve the bulk input batch before collection.", 409)
            confirmation = self._confirmed_settings(payload)
            channel_count = len(self._channel_seed_ids(batch))
            if confirmation["catalog_limit"] == "ALL":
                estimated_requests = confirmation["request_budget"]
            else:
                catalog_pages = math.ceil(int(confirmation["catalog_limit"]) / 50)
                estimated_requests = channel_count * (catalog_pages + catalog_pages)
                if confirmation["include_playlists"]:
                    estimated_requests += channel_count * 2
            confirmation["estimated_request_maximum"] = min(
                confirmation["request_budget"],
                estimated_requests,
            )
            batch["confirmation"] = confirmation
            if plan_lineage:
                batch["research_plan_lineage"] = dict(plan_lineage)
            job, state = self._new_job(batch, confirmation)
            batch["status"] = "COLLECTING"
            batch["collection_job_id"] = job["job_id"]
            batch["collection_state"] = state
        else:
            confirmation = dict(batch.get("confirmation") or {})
            if not confirmation or resume_job.get("batch_id") != batch_id:
                raise PublicDataError("BULK_COLLECTION_CHECKPOINT_INVALID", "The bulk collection checkpoint is invalid.", 409)
            job = dict(resume_job)
            state = dict(batch.get("collection_state") or {})
            if not state:
                raise PublicDataError("BULK_COLLECTION_CHECKPOINT_INVALID", "The bulk collection checkpoint is invalid.", 409)
            job.update({
                "status": "RUNNING",
                "phase": "RESUMING",
                "completed_at": None,
                "failure_code": None,
                "failure_summary": "",
                "diagnostic_id": None,
            })
            state["phase"] = "RESUMING"
            batch["status"] = "COLLECTING"
        prior_requests = int(state.get("official_request_count") or 0)
        remaining_budget = int(confirmation["request_budget"]) - prior_requests
        if remaining_budget < 1:
            raise PublicDataError(
                "BULK_COLLECTION_BUDGET_EXHAUSTED",
                "The confirmed collection request budget has no remaining capacity.",
                409,
            )
        provider_client = self.manager._client(client)
        if resume_job is None:
            self._register_channel_sources(batch)
        cancel_event = self.manager._cancel_events.setdefault(job["job_id"], __import__("threading").Event())
        self.manager._active_jobs.add(job["job_id"])
        self._persist_collection(batch, job, state)
        api = _BoundedClient(
            provider_client,
            remaining_budget,
            cancel_check=cancel_event.is_set,
            progress_callback=lambda resource, params, response, bounded, **info: self._collection_progress(
                batch, job, state, bounded, resource, response, **info
            ),
            request_offset=prior_requests,
            retry_offset=int(state.get("retry_count") or 0),
            quota_offset=int(state.get("quota_units") or 0),
        )
        api.pages = int(state.get("pages") or 0)
        budget_exhausted = False
        cancelled = False
        try:
            direct_ids = self._direct_video_ids(batch)
            relationships: dict[str, set[str]] = defaultdict(set)
            for video_id in direct_ids:
                relationships[video_id].add("DIRECT_VIDEO_SEED")
            catalog_limit = None if confirmation["catalog_limit"] == "ALL" else int(confirmation["catalog_limit"])
            completed_channels = set(state.get("completed_channel_ids", []))
            candidate_ids = list(state.get("candidate_video_ids", []))
            for channel_id in self._channel_seed_ids(batch):
                if channel_id in completed_channels:
                    continue
                channel = batch["resolved_channels"].get(channel_id, {})
                uploads_id = str(channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads") or "")
                if not uploads_id:
                    state["counters"]["unavailable_resources"] += 1
                    state["missing_rows"].append({
                        "resource_type": "channel",
                        "resource_id": channel_id,
                        "status": "UNAVAILABLE",
                        "reason": "PUBLIC_UPLOADS_PLAYLIST_UNAVAILABLE",
                    })
                    completed_channels.add(channel_id)
                    state["completed_channel_ids"] = sorted(completed_channels)
                    self._persist_collection(batch, job, state)
                    continue
                token = None
                channel_count = 0
                pages_for_channel = 0
                candidate_channel_ids = dict(state.get("candidate_channel_ids") or {})
                while pages_for_channel < confirmation["max_pages"] and (catalog_limit is None or channel_count < catalog_limit):
                    page_size = 50 if catalog_limit is None else min(50, catalog_limit - channel_count)
                    params: dict[str, Any] = {
                        "part": "snippet,contentDetails",
                        "playlistId": uploads_id,
                        "maxResults": page_size,
                    }
                    if token:
                        params["pageToken"] = token
                    response = api.get("playlistItems", **params)
                    api.pages += 1
                    pages_for_channel += 1
                    for item in response.get("items", []):
                        video_id = str(item.get("contentDetails", {}).get("videoId") or "")
                        if not VIDEO_ID_RE.fullmatch(video_id):
                            continue
                        relationships[video_id].add("CHANNEL_CATALOG_VIDEO")
                        if video_id not in candidate_ids:
                            candidate_ids.append(video_id)
                        candidate_channel_ids[video_id] = channel_id
                        channel_count += 1
                        if catalog_limit is not None and channel_count >= catalog_limit:
                            break
                    token = response.get("nextPageToken")
                    state.update({
                        "pages": api.pages,
                        "next_page_token": token,
                        "completed_page_marker": f"{channel_id}:{pages_for_channel}",
                        "candidate_video_ids": candidate_ids,
                        "candidate_channel_ids": candidate_channel_ids,
                        "video_relationships": {key: sorted(value) for key, value in relationships.items()},
                    })
                    self._persist_collection(batch, job, state)
                    if not token:
                        break
                completed_channels.add(channel_id)
                state["completed_channel_ids"] = sorted(completed_channels)
                self._persist_collection(batch, job, state)

            for video_id, values in (state.get("video_relationships") or {}).items():
                relationships[video_id].update(values)
            for video_id in candidate_ids:
                relationships[video_id].add("CHANNEL_CATALOG_VIDEO")
            evaluated = dict(state.get("evaluated_videos") or {})
            unresolved_catalog = [
                video_id
                for video_id in candidate_ids
                if video_id not in evaluated and video_id not in batch["resolved_videos"]
            ]
            for group in _chunks(unresolved_catalog):
                response = api.get(
                    "videos",
                    part="snippet,statistics,contentDetails,status",
                    id=",".join(group),
                    maxResults=len(group),
                )
                returned = {
                    str(item.get("id")): dict(item)
                    for item in response.get("items", [])
                    if isinstance(item, Mapping) and item.get("id")
                }
                for video_id in group:
                    if video_id in returned:
                        evaluated[video_id] = returned[video_id]
                    else:
                        evaluated[video_id] = {"id": video_id, "_unavailable": True}
                state["evaluated_videos"] = evaluated
                state["completed_resource_ids"] = sorted(set(state["completed_resource_ids"]) | set(group))
                self._persist_collection(batch, job, state)
            for video_id in direct_ids:
                if video_id not in evaluated:
                    item = batch["resolved_videos"].get(video_id)
                    evaluated[video_id] = dict(item) if item else {"id": video_id, "_unavailable": True}
            state["candidate_video_ids"] = sorted(set(candidate_ids))
            state["candidate_channel_ids"] = dict(state.get("candidate_channel_ids") or {})
            state["video_relationships"] = {key: sorted(value) for key, value in relationships.items()}
            state["evaluated_videos"] = evaluated
            state["counters"]["candidate_videos_resolved"] = len(evaluated)

            if confirmation["include_playlists"]:
                qualifying_unknown = set(evaluated)
                for channel_id in self._channel_seed_ids(batch):
                    response = api.get(
                        "playlists",
                        part="snippet,contentDetails",
                        channelId=channel_id,
                        maxResults=50,
                    )
                    api.pages += 1
                    for playlist in response.get("items", []):
                        playlist_id = str(playlist.get("id") or "")
                        if not playlist_id:
                            continue
                        state["playlist_rows"].append({
                            "playlist_id": playlist_id,
                            "channel_id": channel_id,
                            "title": str(playlist.get("snippet", {}).get("title") or ""),
                            "published_at": str(playlist.get("snippet", {}).get("publishedAt") or ""),
                            "item_count": _public_stat(playlist.get("contentDetails", {}), "itemCount"),
                            "collected_at": state["snapshot_timestamp"],
                            "source_api": PUBLIC_API,
                        })
                        membership = api.get(
                            "playlistItems",
                            part="snippet,contentDetails",
                            playlistId=playlist_id,
                            maxResults=50,
                        )
                        api.pages += 1
                        for member in membership.get("items", []):
                            video_id = str(member.get("contentDetails", {}).get("videoId") or "")
                            if video_id in qualifying_unknown:
                                state["playlist_item_rows"].append({
                                    "playlist_id": playlist_id,
                                    "video_id": video_id,
                                    "position": member.get("snippet", {}).get("position"),
                                    "collected_at": state["snapshot_timestamp"],
                                })
                    state["pages"] = api.pages
                    self._persist_collection(batch, job, state)
        except BudgetExhausted:
            budget_exhausted = True
        except CollectionCancelled:
            cancelled = True
        except Exception as exc:
            state["phase"] = "FAILED"
            self._persist_collection(batch, job, state)
            diagnostic_id = self.manager._write_diagnostic(
                job_id=job["job_id"],
                source_id=job["source_id"],
                phase=state["phase"],
                error=exc,
                counters=state["counters"],
                checkpoint_available=True,
                resumable=True,
            )
            now = iso(self.manager.clock())
            job.update({
                "status": "PARTIAL",
                "phase": "FAILED",
                "updated_at": now,
                "completed_at": now,
                "checkpoint_available": True,
                "resumable": True,
                "failure_code": "BULK_COLLECTION_FAILED",
                "failure_summary": "Bulk public collection failed safely with a retained checkpoint.",
                "diagnostic_id": diagnostic_id,
            })
            batch["status"] = "PARTIAL"
            self._write(batch)
            self.manager._write_job(job)
            raise PublicDataError(
                "BULK_COLLECTION_FAILED",
                f"Bulk public collection failed safely. Job {job['job_id']}; diagnostic {diagnostic_id}.",
                502,
            ) from exc
        finally:
            self.manager._record_connection_usage(api)
            self.manager._cancel_events.pop(job["job_id"], None)
            self.manager._active_jobs.discard(job["job_id"])

        state["official_request_count"] = api.requests
        state["quota_units"] = api.quota_units
        state["retry_count"] = api.retries
        state["pages"] = api.pages
        if budget_exhausted or cancelled:
            state["phase"] = "CANCELLED" if cancelled else "REQUEST_BUDGET_EXHAUSTED"
            now = iso(self.manager.clock())
            status = "CANCELLED" if cancelled else "PARTIAL"
            job.update({
                "status": status,
                "phase": state["phase"],
                "updated_at": now,
                "completed_at": now,
                "official_request_count": api.requests,
                "quota_units": api.quota_units,
                "retry_count": api.retries,
                "pages": api.pages,
                "resource_counts": dict(state["counters"]),
                "checkpoint_available": True,
                "resumable": True,
                "failure_code": "PUBLIC_COLLECTION_CANCELLED" if cancelled else "PUBLIC_REQUEST_BUDGET_EXHAUSTED",
                "failure_summary": "Collection was cancelled by the owner." if cancelled else "The confirmed request budget was reached.",
            })
            batch["status"] = status
            self._persist_collection(batch, job, state)
            return {"batch": batch, "job": job, "dataset": None}

        try:
            return self._publish_completed_batch(batch, job, state)
        except Exception as exc:
            state["phase"] = "DATASET_PUBLICATION_FAILED"
            self._persist_collection(batch, job, state)
            diagnostic_id = self.manager._write_diagnostic(
                job_id=job["job_id"],
                source_id=job["source_id"],
                phase=state["phase"],
                error=exc,
                counters=state["counters"],
                checkpoint_available=True,
                resumable=True,
            )
            now = iso(self.manager.clock())
            job.update({
                "status": "PARTIAL",
                "phase": state["phase"],
                "updated_at": now,
                "completed_at": now,
                "checkpoint_available": True,
                "resumable": True,
                "failure_code": "PUBLIC_DATASET_PUBLICATION_FAILED",
                "failure_summary": "Bulk dataset publication failed safely with no visible partial dataset.",
                "diagnostic_id": diagnostic_id,
            })
            batch["status"] = "PARTIAL"
            self._write(batch)
            self.manager._write_job(job)
            raise PublicDataError(
                "PUBLIC_DATASET_PUBLICATION_FAILED",
                f"Bulk dataset publication failed safely. Job {job['job_id']}; diagnostic {diagnostic_id}.",
                502,
            ) from exc

    def _publish_completed_batch(
        self,
        batch: dict[str, Any],
        job: dict[str, Any],
        state: dict[str, Any],
    ) -> dict[str, Any]:
        validate_bulk_video_identity_state(batch, state)
        confirmation = batch["confirmation"]
        threshold = confirmation["minimum_public_views"]
        threshold_enabled = confirmation["minimum_public_views_enabled"]
        relationships = {
            key: set(value)
            for key, value in (state.get("video_relationships") or {}).items()
        }
        for video_id in self._direct_video_ids(batch):
            relationships.setdefault(video_id, set()).add("DIRECT_VIDEO_SEED")
        channel_records: list[dict[str, Any]] = []
        channel_csv: list[dict[str, Any]] = []
        channel_stats: list[dict[str, Any]] = []
        video_records: list[dict[str, Any]] = []
        video_csv: list[dict[str, Any]] = []
        video_stats: list[dict[str, Any]] = []
        missing_rows = list(state.get("missing_rows") or [])
        base_unavailable_resources = sum(
            1 for row in missing_rows if row.get("status") == "UNAVAILABLE"
        )
        direct_ids = set(self._direct_video_ids(batch))
        catalog_ids = set(state.get("candidate_video_ids") or [])
        relevant_channel_ids = set(self._channel_seed_ids(batch))
        for video_id in direct_ids:
            item = (state.get("evaluated_videos") or {}).get(video_id, {})
            owner_channel_id = str(item.get("snippet", {}).get("channelId") or "")
            if owner_channel_id:
                relevant_channel_ids.add(owner_channel_id)
        for channel_id in sorted(relevant_channel_ids):
            item = batch["resolved_channels"].get(channel_id)
            if not item:
                continue
            record, row, missing = _channel_observation(
                item,
                f"bulk_batch:{batch['batch_id']}",
                state["snapshot_timestamp"],
            )
            channel_csv.append(row)
            channel_stats.append({
                "channel_id": channel_id,
                "subscriber_count": row["subscriber_count"],
                "subscriber_state": row["subscriber_state"],
                "view_count": row["view_count"],
                "video_count": row["video_count"],
                "collected_at": row["collected_at"],
                "source_api": PUBLIC_API,
            })
            if record:
                channel_records.append(record)
            missing_rows.extend(missing)
        state["counters"]["channels_collected"] = len(channel_csv)

        evaluated = state.get("evaluated_videos") or {}
        threshold_outcome: dict[str, dict[str, Any]] = {}
        qualifying_ids: set[str] = set()
        filtered_count = 0
        unavailable_view_count = 0
        for video_id in sorted(set(evaluated) | direct_ids | catalog_ids):
            item = evaluated.get(video_id, {})
            relationship = sorted(relationships.get(video_id, {"CHANNEL_CATALOG_VIDEO"}))
            if item.get("_unavailable"):
                outcome = "UNAVAILABLE"
                view_count = None
                unavailable_view_count += 1
                missing_rows.append({
                    "resource_type": "video",
                    "resource_id": video_id,
                    "status": "UNAVAILABLE",
                    "reason": "DELETED_OR_PRIVATE",
                })
            else:
                view_count = _public_stat(item.get("statistics", {}), "viewCount")
                if view_count is None:
                    outcome = "UNAVAILABLE"
                    unavailable_view_count += 1
                    missing_rows.append({
                        "resource_type": "video",
                        "resource_id": video_id,
                        "status": "MISSING",
                        "reason": "PUBLIC_VIEW_COUNT_UNAVAILABLE",
                    })
                elif threshold_enabled and view_count <= threshold:
                    outcome = "FILTERED_BELOW_PUBLIC_VIEW_THRESHOLD"
                    filtered_count += 1
                else:
                    outcome = "ELIGIBLE_BY_PUBLIC_VIEW_THRESHOLD"
                    qualifying_ids.add(video_id)
                    record, row, missing = _video_observation(
                        item,
                        str(item.get("snippet", {}).get("channelId") or ""),
                        state["snapshot_timestamp"],
                    )
                    row["seed_relationships"] = "|".join(relationship)
                    video_csv.append(row)
                    video_stats.append({
                        "video_id": video_id,
                        "channel_id": row["channel_id"],
                        "views": row["views"],
                        "likes": row["likes"],
                        "comments": row["comments"],
                        "collected_at": row["collected_at"],
                        "source_api": PUBLIC_API,
                    })
                    if record:
                        video_records.append(record)
                    missing_rows.extend(missing)
            threshold_outcome[video_id] = {
                "status": outcome,
                "view_count": view_count,
                "relationships": relationship,
            }
        state["counters"]["qualifying_videos_collected"] = len(qualifying_ids)
        state["counters"]["videos_filtered_below_view_threshold"] = filtered_count
        state["counters"]["videos_with_unavailable_view_count"] = unavailable_view_count
        state["counters"]["unavailable_resources"] = base_unavailable_resources + sum(
            1 for item in evaluated.values() if item.get("_unavailable")
        )
        state["counters"]["direct_videos_collected"] = len(qualifying_ids & direct_ids)
        state["counters"]["catalog_videos_collected"] = len(qualifying_ids & catalog_ids)
        state["counters"]["hidden_public_statistics"] = sum(
            1 for row in missing_rows if row.get("status") == "HIDDEN"
        )
        state["counters"]["private_deleted_resources"] = sum(
            1 for row in missing_rows if row.get("reason") == "DELETED_OR_PRIVATE"
        )

        collected_at = state["snapshot_timestamp"]
        seed_rows: list[dict[str, Any]] = []
        error_rows: list[dict[str, Any]] = []
        for row in batch["rows"]:
            output = {field: row.get(field, "") for field in INPUT_SEED_FIELDS}
            output["minimum_public_views"] = threshold if threshold_enabled else "DISABLED"
            output["collected_at"] = collected_at
            if row.get("validity_status") != "VALID":
                output["collection_status"] = row.get("collection_status") or "INVALID_INPUT"
                output["missing_or_failure_reason"] = row.get("invalid_or_unsupported_reason")
                error_rows.append({
                    "input_row_number": row["input_row_number"],
                    "sanitized_original_input": row["sanitized_original_input"],
                    "status": output["collection_status"],
                    "reason": output["missing_or_failure_reason"],
                })
            elif row.get("duplicate_of_row"):
                output["collection_status"] = "DUPLICATE"
            elif row.get("resolution_status") != "AVAILABLE":
                output["collection_status"] = "UNAVAILABLE"
            elif row.get("canonical_source_type") == "VIDEO":
                outcome = threshold_outcome.get(str(row.get("canonical_video_id")), {})
                output["collection_status"] = outcome.get("status", "UNAVAILABLE")
                output["public_view_count"] = outcome.get("view_count")
                if output["collection_status"] != "ELIGIBLE_BY_PUBLIC_VIEW_THRESHOLD":
                    output["missing_or_failure_reason"] = output["collection_status"]
            else:
                output["collection_status"] = (
                    "COLLECTED" if any(
                        str(item.get("snippet", {}).get("channelId") or "") == row.get("canonical_channel_id")
                        for video_id, item in evaluated.items()
                        if video_id in qualifying_ids
                    ) else "COLLECTED_EMPTY_RESULT"
                )
            seed_rows.append(output)

        tables: dict[str, tuple[Sequence[str], Sequence[Mapping[str, Any]]]] = {
            "input_seeds.csv": (INPUT_SEED_FIELDS, seed_rows),
            "sources.csv": (
                ["source_id", "source_type", "canonical_channel_id", "canonical_video_id", "seed_relationship", "collected_at"],
                [{
                    "source_id": f"bulk_seed_row:{batch['batch_id']}:{row['input_row_number']}",
                    "source_type": row["canonical_source_type"] or "INVALID_INPUT",
                    "canonical_channel_id": row.get("canonical_channel_id", ""),
                    "canonical_video_id": row.get("canonical_video_id", ""),
                    "seed_relationship": row.get("seed_collection_mode", ""),
                    "collected_at": collected_at,
                } for row in batch["rows"]],
            ),
            "channels.csv": (
                ["channel_id", "title", "published_at", "subscriber_count", "subscriber_state", "view_count", "video_count", "collected_at", "source_api"],
                channel_csv,
            ),
            "channel_statistics_snapshots.csv": (
                ["channel_id", "subscriber_count", "subscriber_state", "view_count", "video_count", "collected_at", "source_api"],
                channel_stats,
            ),
            "videos.csv": (
                [
                    "video_id",
                    "channel_id",
                    "title",
                    "description",
                    "published_at",
                    "duration_seconds",
                    "views",
                    "likes",
                    "comments",
                    "thumbnail_url",
                    "thumbnail_urls_json",
                    "category_id",
                    "category_state",
                    "category_title",
                    "category_title_state",
                    "tags_json",
                    "tags_state",
                    "tag_count",
                    "collected_at",
                    "source_api",
                    "seed_relationships",
                ],
                video_csv,
            ),
            "video_statistics_snapshots.csv": (
                ["video_id", "channel_id", "views", "likes", "comments", "collected_at", "source_api"],
                video_stats,
            ),
        }
        if error_rows:
            tables["input_errors.csv"] = (
                ["input_row_number", "sanitized_original_input", "status", "reason"],
                error_rows,
            )
        if confirmation["include_playlists"]:
            playlist_rows = list(state.get("playlist_rows") or [])
            playlist_items = [
                row for row in state.get("playlist_item_rows", [])
                if row.get("video_id") in qualifying_ids
            ]
            if playlist_rows:
                tables["playlists.csv"] = (
                    ["playlist_id", "channel_id", "title", "published_at", "item_count", "collected_at", "source_api"],
                    playlist_rows,
                )
            if playlist_items:
                tables["playlist_items.csv"] = (
                    ["playlist_id", "video_id", "position", "collected_at"],
                    playlist_items,
                )
        requested = [
            "input_seeds",
            "channel_metadata",
            "channel_statistics",
            "video_metadata",
            "video_statistics",
        ]
        if confirmation["include_playlists"]:
            requested.extend(["playlists", "playlist_membership"])
        coverage = {
            "schema_name": "public_coverage_report",
            "schema_version": "1.0.0",
            "source_id": f"bulk_batch:{batch['batch_id']}",
            "dataset_access": "PUBLIC",
            "requested_categories": requested,
            "not_requested_categories": [
                "comments",
                "media",
                "captions",
                "transcripts",
                "private_analytics",
            ],
            "collected_counts": {
                "input_seeds": len(seed_rows),
                "channels": len(channel_csv),
                "videos": len(video_csv),
                "schema_valid_video_records": len(video_records),
                "playlists": len(state.get("playlist_rows") or []),
                "playlist_items": sum(
                    1 for row in state.get("playlist_item_rows", [])
                    if row.get("video_id") in qualifying_ids
                ),
            },
            "missing_counts": {
                "unavailable_values": len(missing_rows),
                "filtered_below_public_view_threshold": state["counters"]["videos_filtered_below_view_threshold"],
                "unavailable_public_view_count": state["counters"]["videos_with_unavailable_view_count"],
            },
            "pagination_complete": True,
            "budget_exhausted": False,
            "snapshot_at": collected_at,
            "api_freshness": collected_at,
            "official_request_count": state["official_request_count"],
            "quota_units": state["quota_units"],
            "retry_count": state["retry_count"],
            "pages": state["pages"],
            "missing_rows": missing_rows,
            "bulk_batch_id": batch["batch_id"],
            "threshold": {
                "enabled": threshold_enabled,
                "minimum_public_views": threshold,
                "comparison": "STRICT_GREATER_THAN" if threshold_enabled else "DISABLED",
                "system_label": "ELIGIBLE_BY_PUBLIC_VIEW_THRESHOLD",
                "disclaimer": "The threshold is an inclusion filter and is not an automatic viral/outlier classification.",
            },
            "collection_limits": {
                "approved_channel_seed_count": len(self._channel_seed_ids(batch)),
                "catalog_limit": confirmation["catalog_limit"],
                "max_pages": confirmation["max_pages"],
                "include_playlists": confirmation["include_playlists"],
                "request_budget": confirmation["request_budget"],
            },
            "per_channel_results": self._per_channel_results(batch, state),
            "counters": dict(state["counters"]),
            "empty_qualifying_corpus": not qualifying_ids,
        }
        state["phase"] = "DATASET_PUBLICATION"
        self._persist_collection(batch, job, state)
        source = {
            "source_id": f"bulk_batch:{batch['batch_id']}",
            "source_mode": "BULK_URL_SEED",
            "label": f"Bulk URL Import {batch['batch_id'][-8:]}",
        }
        manifest, job_contract = self.manager._publish_dataset(
            source=source,
            job_id=job["job_id"],
            collected_at=collected_at,
            tables=tables,
            channel_rows=channel_records,
            video_rows=video_records,
            missing=[str(row.get("reason") or "PUBLIC_VALUE_UNAVAILABLE") for row in missing_rows],
            coverage=coverage,
            parent_dataset_id=None,
            status="COMPLETED",
            request_budget=confirmation["request_budget"],
            plan_lineage=(
                dict(batch["research_plan_lineage"])
                if isinstance(batch.get("research_plan_lineage"), Mapping)
                else None
            ),
        )
        checkpoint_path = self.manager._checkpoint_path(job["job_id"])
        if checkpoint_path.exists():
            checkpoint_path.unlink()
        now = iso(self.manager.clock())
        job.update({
            "status": "COMPLETED",
            "phase": "COMPLETE",
            "updated_at": now,
            "completed_at": now,
            "checkpoint_available": False,
            "resumable": False,
            "resource_counts": dict(state["counters"]),
            "per_channel_results": list(state.get("per_channel_results") or []),
            "result_dataset_id": manifest["dataset_id"],
            "failure_code": None,
            "failure_summary": "",
            "diagnostic_id": None,
            "contract": job_contract,
            "audit_history": list(job.get("audit_history") or []) + [{
                "event": "DATASET_PUBLISHED",
                "status": "COMPLETED",
                "at": now,
                "dataset_id": manifest["dataset_id"],
            }],
        })
        batch["status"] = "COMPLETED"
        batch["dataset_id"] = manifest["dataset_id"]
        batch["collection_state"] = state
        self._write(batch)
        self.manager._write_job(job)
        return {
            "batch": batch,
            "job": job,
            "dataset": self.manager.dataset_detail(manifest["dataset_id"]),
        }

    def resume(self, job_id: str, *, client: Any | None = None) -> dict[str, Any]:
        job = next((item for item in self.manager.list_jobs() if item.get("job_id") == job_id), None)
        if job is None or job.get("collection_type") != "BULK_PUBLIC_URL_SEED":
            raise PublicDataError("PUBLIC_COLLECTION_NOT_RESUMABLE", "The bulk collection has no owner-resumable checkpoint.", 409)
        if job.get("status") == "COMPLETED" and job.get("result_dataset_id"):
            batch = self._read(str(job["batch_id"]))
            return {
                "batch": batch,
                "job": job,
                "dataset": self.manager.dataset_detail(str(job["result_dataset_id"])),
            }
        if job.get("phase") == "DATASET_PUBLICATION_FAILED":
            return self.replay_publication(job_id)
        if not job.get("resumable"):
            raise PublicDataError("PUBLIC_COLLECTION_NOT_RESUMABLE", "The bulk collection has no owner-resumable checkpoint.", 409)
        if not self.manager._checkpoint_path(job_id).exists():
            raise PublicDataError("BULK_COLLECTION_CHECKPOINT_INVALID", "The bulk collection checkpoint is unavailable.", 409)
        return self.collect(str(job["batch_id"]), client=client, resume_job=job)

    def replay_publication(self, job_id: str) -> dict[str, Any]:
        job = next((item for item in self.manager.list_jobs() if item.get("job_id") == job_id), None)
        if job is None or job.get("collection_type") != "BULK_PUBLIC_URL_SEED":
            raise PublicDataError("PUBLIC_COLLECTION_NOT_RESUMABLE", "The bulk collection job was not found.", 404)
        if job.get("status") == "COMPLETED" and job.get("result_dataset_id"):
            batch = self._read(str(job["batch_id"]))
            return {
                "batch": batch,
                "job": job,
                "dataset": self.manager.dataset_detail(str(job["result_dataset_id"])),
            }
        if job.get("phase") != "DATASET_PUBLICATION_FAILED" or not job.get("resumable"):
            raise PublicDataError(
                "BULK_PUBLICATION_REPLAY_NOT_AVAILABLE",
                "Offline publication replay is available only after a dataset publication failure.",
                409,
            )
        checkpoint_path = self.manager._checkpoint_path(job_id)
        if not checkpoint_path.exists():
            raise PublicDataError(
                "BULK_COLLECTION_CHECKPOINT_INVALID",
                "The bulk publication checkpoint is unavailable.",
                409,
            )
        checkpoint = _json(checkpoint_path, {})
        batch = self._read(str(job["batch_id"]))
        state = dict(batch.get("collection_state") or {})
        if (
            checkpoint.get("job_id") != job_id
            or checkpoint.get("batch_id") != batch.get("batch_id")
            or checkpoint.get("phase") != "DATASET_PUBLICATION_FAILED"
            or not checkpoint.get("resume_authorized")
        ):
            raise PublicDataError(
                "BULK_COLLECTION_CHECKPOINT_INVALID",
                "The bulk publication checkpoint identity or state is invalid.",
                409,
            )
        expected_channels = set(self._channel_seed_ids(batch))
        completed_channels = set(state.get("completed_channel_ids") or [])
        candidate_ids = set(state.get("candidate_video_ids") or [])
        candidate_ids.update(self._direct_video_ids(batch))
        evaluated_ids = set((state.get("evaluated_videos") or {}).keys())
        if expected_channels != completed_channels:
            raise PublicDataError(
                "BULK_PUBLICATION_REPLAY_INCOMPLETE",
                "The checkpoint does not contain every confirmed channel result.",
                409,
            )
        if candidate_ids != evaluated_ids:
            raise PublicDataError(
                "BULK_PUBLICATION_REPLAY_INCOMPLETE",
                "The checkpoint does not contain every confirmed video evaluation.",
                409,
            )
        for field in ("official_request_count", "quota_units", "retry_count", "pages"):
            if int(checkpoint.get(field) or 0) != int(state.get(field) or 0):
                raise PublicDataError(
                    "BULK_COLLECTION_CHECKPOINT_INVALID",
                    f"The checkpoint {field} does not match canonical collection state.",
                    409,
                )
        try:
            validate_bulk_video_identity_state(batch, state)
        except ValueError as exc:
            raise PublicDataError(
                "BULK_EXTERNAL_VIDEO_ID_INVALID",
                "The checkpoint contains a malformed external YouTube video identity.",
                409,
            ) from exc
        try:
            return self._publish_completed_batch(batch, job, state)
        except Exception as exc:
            state["phase"] = "DATASET_PUBLICATION_FAILED"
            self._persist_collection(batch, job, state)
            diagnostic_id = self.manager._write_diagnostic(
                job_id=job["job_id"],
                source_id=job["source_id"],
                phase=state["phase"],
                error=exc,
                counters=state["counters"],
                checkpoint_available=True,
                resumable=True,
            )
            now = iso(self.manager.clock())
            job.update({
                "status": "PARTIAL",
                "phase": state["phase"],
                "updated_at": now,
                "completed_at": now,
                "checkpoint_available": True,
                "resumable": True,
                "failure_code": "PUBLIC_DATASET_PUBLICATION_FAILED",
                "failure_summary": "Bulk dataset publication failed safely with no visible partial dataset.",
                "diagnostic_id": diagnostic_id,
            })
            batch["status"] = "PARTIAL"
            self._write(batch)
            self.manager._write_job(job)
            if isinstance(exc, PublicDataError):
                raise
            raise PublicDataError(
                "PUBLIC_DATASET_PUBLICATION_FAILED",
                f"Bulk dataset publication replay failed safely. Job {job['job_id']}; diagnostic {diagnostic_id}.",
                502,
            ) from exc
