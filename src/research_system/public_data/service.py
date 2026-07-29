from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import threading
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse

from ..shared.identity.ids import deterministic_id, generated_run_id
from ..shared.parsing.common import duration_to_seconds
from ..shared.retry.policy import RetryPolicy
from ..shared.schemas.registry import SchemaRegistry
from ..shared.storage.atomic import atomic_write_bytes, atomic_write_json, sha256_bytes, sha256_file
from ..shared.validation.policies import validate_no_secret_fields
from ..shared.validation.policies import validate_instance
from .credential_store import CredentialStore, CredentialStoreError, WindowsCredentialStore
from .contracts import CONTRACT_VERSION, SharedContractRegistry
from .youtube_identity import (
    is_youtube_video_id,
    validate_external_video_id_files,
    validate_external_video_id_tables,
    validate_youtube_video_id,
)


PUBLIC_SOURCE_MODES = {"CHANNEL", "MARKET_QUERY"}
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
HANDLE_RE = re.compile(r"^[A-Za-z0-9._-]{1,30}$")
PUBLIC_API = "YOUTUBE_DATA_API"
VIDEO_METADATA_STATES = {
    "PRESENT",
    "NOT_RETURNED",
    "NOT_REQUESTED_HISTORICALLY",
    "UNSUPPORTED",
    "UNAVAILABLE",
}
LOCAL_VIDEO_CATEGORY_TITLES: dict[str, str] = {}
NON_ASCII_SOURCE_DISPLAY_CORRECTIONS = {
    "UCXwOVioPSL6T3mBvcGFuOYg": "경제초고수",
}


class PublicDataError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class BudgetExhausted(RuntimeError):
    pass


class CollectionCancelled(RuntimeError):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PublicDataError("PUBLIC_DATA_STATE_INVALID", "Public data state is not valid JSON.", 500) from exc


def _csv_bytes(fields: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(fields), extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _portable_row_count(name: str, data: bytes) -> int | None:
    if not name.lower().endswith(".csv"):
        return None
    return max(0, sum(1 for _ in csv.reader(io.StringIO(data.decode("utf-8")))) - 1)


def _assert_export_safe(files: Mapping[str, bytes]) -> None:
    if len(files) != len(set(files)):
        raise PublicDataError("PUBLIC_EXPORT_UNSAFE", "Duplicate export paths were rejected.", 500)
    forbidden = ("api_key", "client_secret", "refresh_token", "authorization_header", "__pycache__")
    for name, data in files.items():
        portable = name.replace("\\", "/")
        if not portable or portable.startswith("/") or ".." in portable.split("/") or re.match(r"^[A-Za-z]:", portable):
            raise PublicDataError("PUBLIC_EXPORT_UNSAFE", "An unsafe export path was rejected.", 500)
        lowered = data.decode("utf-8", errors="ignore").casefold()
        if any(token in lowered for token in forbidden) or re.search(r"[A-Za-z]:\\[^\r\n\"]+", lowered):
            raise PublicDataError("PUBLIC_EXPORT_UNSAFE", "Credential or local-path material was rejected from the export.", 500)


def _safe_text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str):
        raise PublicDataError("PUBLIC_DATA_INPUT_INVALID", f"{field} must be text.")
    value = value.strip()
    if not value or len(value) > limit or "\x00" in value or ".." in value:
        raise PublicDataError("PUBLIC_DATA_INPUT_INVALID", f"{field} is invalid or unsafe.")
    return value


def _safe_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _public_stat(statistics: Mapping[str, Any], name: str) -> int | None:
    return _safe_int(statistics.get(name))


def _video_observation(
    item: Mapping[str, Any],
    fallback_channel_id: str,
    collected_at: str,
) -> tuple[dict[str, Any] | None, dict[str, Any], list[dict[str, str]]]:
    snippet = item.get("snippet") if isinstance(item.get("snippet"), Mapping) else {}
    statistics = item.get("statistics") if isinstance(item.get("statistics"), Mapping) else {}
    details = item.get("contentDetails") if isinstance(item.get("contentDetails"), Mapping) else {}
    video_id = validate_youtube_video_id(str(item.get("id") or ""))
    channel_id = str(snippet.get("channelId") or fallback_channel_id or "")
    title = str(snippet.get("title") or "")
    published_at = str(snippet.get("publishedAt") or "")
    duration_raw = str(details.get("duration") or "")
    views = _public_stat(statistics, "viewCount")
    try:
        duration_seconds = duration_to_seconds(duration_raw)
    except ValueError:
        duration_seconds = None
    thumbnail_url = str((snippet.get("thumbnails") or {}).get("default", {}).get("url") or "")
    description = str(snippet.get("description") or "")
    thumbnail_values = snippet.get("thumbnails")
    thumbnail_urls = {
        str(name): str(value.get("url"))
        for name, value in (
            thumbnail_values.items()
            if isinstance(thumbnail_values, Mapping)
            else []
        )
        if isinstance(value, Mapping) and value.get("url") is not None
    }
    category_returned = "categoryId" in snippet
    category_id = (
        str(snippet.get("categoryId"))
        if category_returned and snippet.get("categoryId") is not None
        else ""
    )
    category_state = "PRESENT" if category_returned else "NOT_RETURNED"
    category_title = LOCAL_VIDEO_CATEGORY_TITLES.get(category_id, "")
    category_title_state = "PRESENT" if category_title else "UNSUPPORTED"
    tags_returned = "tags" in snippet
    tags_value = snippet.get("tags")
    if not tags_returned:
        tags: list[str] | None = None
        tags_state = "NOT_RETURNED"
    elif isinstance(tags_value, list) and all(isinstance(tag, str) for tag in tags_value):
        tags = list(tags_value)
        tags_state = "PRESENT"
    else:
        tags = None
        tags_state = "UNSUPPORTED"
    csv_row = {
        "video_id": video_id,
        "channel_id": channel_id,
        "title": title,
        "description": description,
        "published_at": published_at,
        "duration_seconds": duration_seconds,
        "views": views,
        "likes": _public_stat(statistics, "likeCount"),
        "comments": _public_stat(statistics, "commentCount"),
        "thumbnail_url": thumbnail_url,
        "thumbnail_urls_json": json.dumps(
            thumbnail_urls, ensure_ascii=False, separators=(",", ":")
        ),
        "category_id": category_id,
        "category_state": category_state,
        "category_title": category_title,
        "category_title_state": category_title_state,
        "tags_json": (
            json.dumps(tags, ensure_ascii=False, separators=(",", ":"))
            if tags is not None
            else ""
        ),
        "tags_state": tags_state,
        "tag_count": len(tags) if tags is not None else "",
        "collected_at": collected_at,
        "source_api": PUBLIC_API,
    }
    missing: list[dict[str, str]] = []
    required = {
        "video_id": video_id,
        "channel_id": channel_id,
        "title": title,
        "published_at": published_at,
        "duration": duration_seconds,
        "views": views,
    }
    for field, value in required.items():
        if value in (None, ""):
            missing.append({
                "resource_type": "video",
                "resource_id": video_id or "UNKNOWN",
                "status": "MISSING",
                "reason": f"PUBLIC_{field.upper()}_UNAVAILABLE",
            })
    if missing:
        return None, csv_row, missing
    record = {
        "schema_name": "competitor_video_record",
        "schema_version": "1.0.0",
        "created_at": collected_at,
        "competitor_video_record_id": deterministic_id("public_video", video_id),
        "video_id": video_id,
        "youtube_channel_id": channel_id,
        "title": title,
        "published_at": published_at,
        "duration_seconds": duration_seconds,
        "public_metrics": {
            "views": views,
            "likes": csv_row["likes"],
            "comments": csv_row["comments"],
            "subscriber_count": None,
        },
        "thumbnail_reference": deterministic_id("public_thumbnail_metadata", video_id),
        "collected_at": collected_at,
        "raw_fields": {
            "description": description,
            "thumbnail_url": thumbnail_url,
            "thumbnail_urls": thumbnail_urls,
            "duration": duration_raw,
            "category_id": category_id,
            "category_state": category_state,
            "category_title": category_title,
            "category_title_state": category_title_state,
            "tags": tags,
            "tags_state": tags_state,
        },
        "human_annotations": {},
        "ai_annotations": {},
        "provenance": [{
            "source_id": deterministic_id("youtube_video", video_id),
            "source_type": PUBLIC_API,
            "observed_at": collected_at,
        }],
    }
    return record, csv_row, missing


def _channel_observation(item: Mapping[str, Any], source_id: str, collected_at: str) -> tuple[dict[str, Any] | None, dict[str, Any], list[dict[str, str]]]:
    snippet = item.get("snippet") if isinstance(item.get("snippet"), Mapping) else {}
    statistics = item.get("statistics") if isinstance(item.get("statistics"), Mapping) else {}
    channel_id = str(item.get("id") or "")
    title = str(snippet.get("title") or "")
    hidden = bool(statistics.get("hiddenSubscriberCount", False))
    subscribers = None if hidden else _public_stat(statistics, "subscriberCount")
    csv_row = {"channel_id":channel_id,"title":title,"published_at":str(snippet.get("publishedAt") or ""),"subscriber_count":subscribers,"subscriber_state":"HIDDEN" if hidden else "PUBLIC_OR_MISSING","view_count":_public_stat(statistics,"viewCount"),"video_count":_public_stat(statistics,"videoCount"),"collected_at":collected_at,"source_api":PUBLIC_API}
    missing: list[dict[str, str]] = []
    if hidden or subscribers is None:
        missing.append({"resource_type":"channel","resource_id":channel_id or "UNKNOWN","status":"HIDDEN" if hidden else "MISSING","reason":"PUBLIC_SUBSCRIBER_COUNT_HIDDEN" if hidden else "PUBLIC_SUBSCRIBER_COUNT_UNAVAILABLE"})
    if not channel_id or not title:
        missing.append({"resource_type":"channel","resource_id":channel_id or "UNKNOWN","status":"MISSING","reason":"PUBLIC_CHANNEL_IDENTITY_UNAVAILABLE"})
        return None, csv_row, missing
    record: dict[str, Any] = {"schema_name":"competitor_channel_record","schema_version":"1.0.0","created_at":collected_at,"competitor_id":deterministic_id("public_competitor",source_id,channel_id),"youtube_channel_id":channel_id,"channel_name":title,"channel_url":f"https://www.youtube.com/channel/{channel_id}","collected_at":collected_at,"subscriber_count":subscribers,"hidden_subscriber_count":hidden,"provenance":[{"source_id":source_id,"source_type":PUBLIC_API,"observed_at":collected_at}]}
    video_count = _public_stat(statistics, "videoCount")
    if video_count is not None:
        record["total_video_count"] = video_count
    return record, csv_row, missing


def normalize_channel_reference(value: str) -> tuple[str, str]:
    raw = _safe_text(value, "channel", 300)
    if CHANNEL_ID_RE.fullmatch(raw):
        return "id", raw
    handle = raw[1:] if raw.startswith("@") else None
    if handle and HANDLE_RE.fullmatch(handle):
        return "handle", handle
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = parsed.netloc.lower().split(":", 1)[0]
    if host not in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        raise PublicDataError("PUBLIC_SOURCE_INVALID", "Channel source must be a public YouTube channel URL, handle, or channel ID.")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) == 2 and parts[0] == "channel" and CHANNEL_ID_RE.fullmatch(parts[1]):
        return "id", parts[1]
    if parts and parts[0].startswith("@") and HANDLE_RE.fullmatch(parts[0][1:]):
        return "handle", parts[0][1:]
    raise PublicDataError("PUBLIC_SOURCE_INVALID", "Only /channel/UC... and /@handle YouTube URLs are supported.")


class _BoundedClient:
    def __init__(
        self,
        client: Any,
        budget: int,
        cancel_check: Callable[[], bool] | None = None,
        progress_callback: Callable[..., None] | None = None,
        request_offset: int = 0,
        retry_offset: int = 0,
        quota_offset: int = 0,
    ):
        self.client = client
        self.budget = budget
        self.cancel_check = cancel_check or (lambda: False)
        self.progress_callback = progress_callback
        self._request_offset = request_offset
        self._retry_offset = retry_offset
        self._quota_offset = quota_offset
        self._request_attempts = 0
        self.requests = request_offset
        self.retries = retry_offset
        self.pages = 0
        self.quota_units = quota_offset

    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        if self.cancel_check():
            raise CollectionCancelled("Collection was cancelled by the owner.")
        if self._request_attempts >= self.budget:
            raise BudgetExhausted("The owner request budget was reached.")
        for attempt in range(2):
            if self._request_attempts >= self.budget:
                raise BudgetExhausted("The owner request budget was reached.")
            self._request_attempts += 1
            self.requests += 1
            self.quota_units += 100 if resource == "search" else 1
            try:
                response = self.client.get(resource, **params)
                if self.progress_callback:
                    self.progress_callback(
                        resource,
                        params,
                        response,
                        self,
                        request_succeeded=True,
                        error=None,
                    )
                return response
            except Exception as exc:
                if self.progress_callback:
                    self.progress_callback(
                        resource,
                        params,
                        None,
                        self,
                        request_succeeded=False,
                        error=exc,
                    )
                if attempt == 0 and bool(getattr(exc, "retryable", False)) and self._request_attempts < self.budget:
                    self.retries += 1
                    if self.progress_callback:
                        self.progress_callback(
                            resource,
                            params,
                            None,
                            self,
                            request_succeeded=False,
                            error=exc,
                            retry_scheduled=True,
                        )
                    continue
                raise
        raise RuntimeError("bounded request failed")


class PublicDataManager:
    """File-backed, owner-triggered public-data registry and snapshot service."""

    def __init__(
        self,
        root: Path | str,
        *,
        credential_store: CredentialStore | None = None,
        client_factory: Callable[[str], Any] | None = None,
        contracts: SharedContractRegistry | None = None,
        clock: Callable[[], datetime] = utc_now,
    ):
        self.root = Path(root).resolve() / "public_research_data"
        self.credential_store = credential_store or WindowsCredentialStore()
        self.client_factory = client_factory
        self.contracts = contracts or SharedContractRegistry()
        self.clock = clock
        self._cancel_events: dict[str, threading.Event] = {}
        self._active_jobs: set[str] = set()
        if self.jobs_path.exists():
            self.reconcile_stale_jobs()

    def _diagnostic_path(self, diagnostic_id: str) -> Path:
        return self.root / "diagnostics" / f"{diagnostic_id.replace(':', '_')}.json"

    def _checkpoint_path(self, job_id: str) -> Path:
        return self.root / "checkpoints" / f"{job_id}.json"

    def _safe_exception_code(self, error: BaseException) -> str:
        if isinstance(error, PublicDataError):
            return error.code
        if isinstance(error, BudgetExhausted):
            return "PUBLIC_REQUEST_BUDGET_EXHAUSTED"
        if isinstance(error, CollectionCancelled):
            return "PUBLIC_COLLECTION_CANCELLED"
        return "PUBLIC_COLLECTION_INTERNAL_FAILURE"

    def _safe_exception_summary(self, error: BaseException) -> str:
        if isinstance(error, PublicDataError):
            return error.message
        if isinstance(error, BudgetExhausted):
            return "The owner request budget was reached."
        if isinstance(error, CollectionCancelled):
            return "Collection was cancelled by the owner."
        return "The public collection failed safely before terminal completion."

    def _write_diagnostic(
        self,
        *,
        job_id: str,
        source_id: str,
        phase: str,
        error: BaseException | None,
        counters: Mapping[str, Any],
        checkpoint_available: bool | None,
        resumable: bool,
    ) -> str:
        code = self._safe_exception_code(error) if error else "PUBLIC_JOB_INTERRUPTED"
        diagnostic_id = deterministic_id("public_diagnostic", job_id, code)
        payload = {
            "schema_name": "public_collection_diagnostic",
            "schema_version": "1.0.0",
            "diagnostic_id": diagnostic_id,
            "job_id": job_id,
            "source_id": source_id,
            "phase": phase,
            "exception_class": type(error).__name__ if error else "ExecutionInterrupted",
            "failure_code": code,
            "summary": self._safe_exception_summary(error) if error else "Execution ended before terminal state persistence.",
            "created_at": iso(self.clock()),
            "counters": dict(counters),
            "checkpoint_available": checkpoint_available,
            "resumable": resumable,
            "publication_staging_existed": None,
            "retry_safe": resumable,
        }
        atomic_write_json(self._diagnostic_path(diagnostic_id), payload)
        return diagnostic_id

    def _write_checkpoint(
        self,
        *,
        job: Mapping[str, Any],
        progress: Mapping[str, Any],
    ) -> None:
        checkpoint = {
            "schema_name": "public_collection_checkpoint",
            "schema_version": "1.0.0",
            "job_id": job["job_id"],
            "source_id": job["source_id"],
            "source_mode": job["source_mode"],
            "request_budget": job["request_budget"],
            "max_pages": job["max_pages"],
            "max_results": job["max_results"],
            "phase": progress.get("phase", "REQUESTING"),
            "next_page_token": progress.get("last_successful_cursor"),
            "completed_page_marker": progress.get("completed_page_marker"),
            "completed_resource_ids": sorted(set(progress.get("completed_resource_ids", []))),
            "resource_counts": dict(progress.get("resource_counts", {})),
            "hidden_count": progress.get("hidden_count", 0),
            "unavailable_count": progress.get("unavailable_count", 0),
            "deleted_private_count": progress.get("deleted_private_count", 0),
            "official_request_count": progress.get("official_request_count"),
            "retry_count": progress.get("retry_count"),
            "quota_units": progress.get("quota_units"),
            "pages": progress.get("pages"),
            "request_budget_remaining": max(
                0,
                int(job["request_budget"]) - int(progress.get("official_request_count") or 0),
            ),
            "snapshot_timestamp": progress.get("snapshot_timestamp"),
            "parent_dataset_id": job.get("parent_dataset_id"),
            "resume_authorized": True,
        }
        atomic_write_json(self._checkpoint_path(str(job["job_id"])), checkpoint)

    def _progress_callback(
        self,
        *,
        job: dict[str, Any],
        progress: dict[str, Any],
        resource: str,
        params: Mapping[str, Any],
        response: Mapping[str, Any] | None,
        api: _BoundedClient,
        request_succeeded: bool,
        error: BaseException | None,
        retry_scheduled: bool = False,
    ) -> None:
        progress["official_request_count"] = api.requests
        progress["retry_count"] = api.retries
        progress["quota_units"] = api.quota_units
        progress["counter_history_complete"] = True
        if retry_scheduled:
            progress["phase"] = "RETRY_SCHEDULED"
        elif request_succeeded:
            progress["phase"] = {
                "channels": "CHANNEL_METADATA",
                "playlistItems": "PUBLIC_PLAYLIST_ITEMS",
                "videos": "VIDEO_BATCH",
                "playlists": "PUBLIC_PLAYLISTS",
            }.get(resource, "REQUESTING")
            items = response.get("items", []) if isinstance(response, Mapping) else []
            if isinstance(items, list):
                count_key = {
                    "channels": "channels",
                    "playlistItems": "playlist_items",
                    "videos": "videos",
                    "playlists": "playlists",
                }.get(resource)
                if count_key:
                    progress["resource_counts"][count_key] = (
                        int(progress["resource_counts"].get(count_key, 0) or 0) + len(items)
                    )
                for item in items:
                    if not isinstance(item, Mapping):
                        continue
                    raw_id = item.get("id")
                    if isinstance(raw_id, Mapping):
                        raw_id = raw_id.get("videoId") or raw_id.get("channelId") or raw_id.get("playlistId")
                    identity = str(
                        raw_id
                        or item.get("contentDetails", {}).get("videoId")
                        or item.get("snippet", {}).get("playlistId")
                        or ""
                    )
                    if identity:
                        progress["completed_resource_ids"].append(identity)
            progress["last_successful_cursor"] = (
                str(response.get("nextPageToken"))
                if isinstance(response, Mapping) and response.get("nextPageToken")
                else None
            )
        else:
            progress["phase"] = "REQUEST_FAILED"
        job.update({
            "phase": progress["phase"],
            "updated_at": iso(self.clock()),
            "official_request_count": progress["official_request_count"],
            "retry_count": progress["retry_count"],
            "quota_units": progress["quota_units"],
            "pages": progress.get("pages", 0),
            "resource_counts": dict(progress["resource_counts"]),
            "hidden_count": progress.get("hidden_count", 0),
            "unavailable_count": progress.get("unavailable_count", 0),
            "deleted_private_count": progress.get("deleted_private_count", 0),
            "checkpoint_available": True,
            "counter_history_complete": True,
        })
        self._write_checkpoint(job=job, progress=progress)
        self._write_job(job)

    def reconcile_stale_jobs(self) -> list[str]:
        jobs = self.list_jobs()
        changed: list[str] = []
        now = iso(self.clock())
        for job in jobs:
            job_id = str(job.get("job_id") or "")
            if not job_id or job.get("status") != "RUNNING" or job_id in self._active_jobs:
                continue
            checkpoint_available = self._checkpoint_path(job_id).exists()
            previous_status = job.get("status")
            job.update({
                "status": "INTERRUPTED",
                "phase": "INTERRUPTED",
                "updated_at": now,
                "completed_at": now,
                "checkpoint_available": checkpoint_available,
                "resumable": checkpoint_available,
                "counter_history_complete": False,
                "official_request_count": None,
                "retry_count": None,
                "pages": None,
                "resource_counts": {
                    "channels": None,
                    "videos": None,
                    "playlists": None,
                    "playlist_items": None,
                },
                "failure_code": "PUBLIC_JOB_INTERRUPTED",
                "failure_summary": "Execution ended before terminal state persistence.",
                "diagnostic_id": self._write_diagnostic(
                    job_id=job_id,
                    source_id=str(job.get("source_id") or ""),
                    phase="INTERRUPTED",
                    error=None,
                    counters={
                        "official_request_count": None,
                        "retry_count": None,
                        "pages": None,
                        "resource_counts": {
                            "channels": None,
                            "videos": None,
                            "playlists": None,
                            "playlist_items": None,
                        },
                    },
                    checkpoint_available=checkpoint_available,
                    resumable=checkpoint_available,
                ),
            })
            history = list(job.get("audit_history") or [])
            history.append({
                "event": "STALE_RUNNING_RECONCILED",
                "from_status": previous_status,
                "to_status": "INTERRUPTED",
                "at": now,
            })
            job["audit_history"] = history
            changed.append(job_id)
        if changed:
            self._ensure()
            atomic_write_json(self.jobs_path, jobs)
        return changed

    def _finalize_job_failure(
        self,
        *,
        job: dict[str, Any],
        progress: dict[str, Any],
        error: BaseException,
        phase: str,
    ) -> tuple[dict[str, Any], str]:
        checkpoint_available = self._checkpoint_path(str(job["job_id"])).exists()
        resumable = checkpoint_available
        status = "PARTIAL" if resumable else "FAILED"
        job.update({
            "status": status,
            "phase": phase,
            "updated_at": iso(self.clock()),
            "completed_at": iso(self.clock()),
            "checkpoint_available": checkpoint_available,
            "resumable": resumable,
            "counter_history_complete": bool(progress.get("counter_history_complete", False)),
            "failure_code": self._safe_exception_code(error),
            "failure_summary": self._safe_exception_summary(error),
            "official_request_count": progress.get("official_request_count"),
            "retry_count": progress.get("retry_count"),
            "quota_units": progress.get("quota_units"),
            "pages": progress.get("pages"),
            "resource_counts": dict(progress.get("resource_counts", {})),
            "hidden_count": progress.get("hidden_count", 0),
            "unavailable_count": progress.get("unavailable_count", 0),
            "deleted_private_count": progress.get("deleted_private_count", 0),
            "result_dataset_id": None,
        })
        diagnostic_id = self._write_diagnostic(
            job_id=str(job["job_id"]),
            source_id=str(job["source_id"]),
            phase=phase,
            error=error,
            counters={
                "official_request_count": job["official_request_count"],
                "retry_count": job["retry_count"],
                "pages": job["pages"],
                "resource_counts": job["resource_counts"],
            },
            checkpoint_available=checkpoint_available,
            resumable=resumable,
        )
        job["diagnostic_id"] = diagnostic_id
        history = list(job.get("audit_history") or [])
        history.append({
            "event": "JOB_TERMINALIZED",
            "from_status": "RUNNING",
            "to_status": status,
            "at": job["completed_at"],
            "failure_code": job["failure_code"],
        })
        job["audit_history"] = history
        self._write_job(job)
        return job, diagnostic_id

    @property
    def sources_path(self) -> Path:
        return self.root / "sources.json"

    @property
    def jobs_path(self) -> Path:
        return self.root / "jobs.json"

    @property
    def exports_path(self) -> Path:
        return self.root / "exports.json"

    def _ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def connection_status(self) -> dict[str, Any]:
        try:
            configured = bool(self.credential_store.exists())
            store_error = ""
        except Exception:
            configured = False
            store_error = "SECURE_STORE_UNAVAILABLE"
        connection = _json(self.root / "connection.json", {})
        usage = _json(self.root / "connection_usage.json", {})
        return {
            "configured": configured,
            "ready": configured and not store_error,
            "classification": "PUBLIC_YOUTUBE_DATA",
            "dataset_access": "PUBLIC",
            "connection_id": connection.get("connection_id"),
            "request_count": int(usage.get("request_count", 0) or 0),
            "quota_units": int(usage.get("quota_units", 0) or 0),
            "last_used_at": usage.get("last_used_at"),
            "store_error": store_error,
        }

    def save_connection(self, api_key: str) -> dict[str, Any]:
        if not isinstance(api_key, str) or not api_key.strip() or len(api_key.strip()) > 300:
            raise PublicDataError("PUBLIC_CREDENTIAL_INVALID", "A non-empty public API key is required.")
        try:
            self.credential_store.save(api_key.strip())
        except CredentialStoreError as exc:
            raise PublicDataError("PUBLIC_CREDENTIAL_STORE_FAILED", "The Research secure credential store rejected the key.", 500) from exc
        self._ensure()
        timestamp = iso(self.clock())
        existing = _json(self.root / "connection.json", {})
        connection = self.contracts.validate("data_connection_reference", {
            "schema_name": "data_connection_reference",
            "schema_version": CONTRACT_VERSION,
            "connection_id": existing.get("connection_id") or deterministic_id("public_connection", "youtube_data_api"),
            "connection_type": "PUBLIC_YOUTUBE_DATA",
            "studio_channel_ids": [],
            "authorized_account_scope": "PUBLIC_YOUTUBE_DATA_API",
            "authorization_classification": "PUBLIC_NO_AUTHORIZATION",
            "status": "ACTIVE",
            "created_at": existing.get("created_at") or timestamp,
            "validated_at": timestamp,
            "revoked_at": None,
        })
        atomic_write_json(self.root / "connection.json", connection)
        return self.connection_status()

    def revoke_connection(self) -> dict[str, Any]:
        try:
            self.credential_store.delete()
        except Exception as exc:
            raise PublicDataError("PUBLIC_CREDENTIAL_REVOKE_FAILED", "The Research secure credential could not be revoked.", 500) from exc
        existing = _json(self.root / "connection.json", {})
        if existing:
            timestamp = iso(self.clock())
            existing.update({"status": "PERMISSION_REVOKED", "validated_at": None, "revoked_at": timestamp})
            self.contracts.validate("data_connection_reference", existing)
            atomic_write_json(self.root / "connection.json", existing)
        return self.connection_status()

    def _read_secret(self) -> str:
        try:
            return self.credential_store.read_value()
        except Exception as exc:
            raise PublicDataError("PUBLIC_API_CONFIGURATION_REQUIRED", "Configure the Research public API credential before this action.", 409) from exc

    def _client(self, client: Any | None = None) -> Any:
        if client is not None:
            return client
        if self.client_factory is None:
            from ..shared.youtube_api.client import YouTubeApiClient
            return YouTubeApiClient(self._read_secret(), retry_policy=RetryPolicy(max_attempts=1))
        return self.client_factory(self._read_secret())

    def _record_connection_usage(self, api: _BoundedClient) -> None:
        self._ensure()
        current = _json(self.root / "connection_usage.json", {})
        current.update({
            "request_count": int(current.get("request_count", 0) or 0) + api._request_attempts,
            "quota_units": int(current.get("quota_units", 0) or 0) + (api.quota_units - api._quota_offset),
            "last_used_at": iso(self.clock()),
        })
        atomic_write_json(self.root / "connection_usage.json", current)

    def list_sources(self) -> list[dict[str, Any]]:
        # Keep the historical persisted record immutable while correcting the
        # owner-facing label from its canonical channel identity.
        sources = list(_json(self.sources_path, []))
        visible: list[dict[str, Any]] = []
        for source in sources:
            item = dict(source)
            corrected = NON_ASCII_SOURCE_DISPLAY_CORRECTIONS.get(
                str(item.get("canonical_channel_id") or "")
            )
            if corrected:
                item["label"] = corrected
                shared = item.get("shared_channel_reference")
                if isinstance(shared, dict):
                    item["shared_channel_reference"] = {
                        **shared,
                        "display_name": corrected,
                    }
            visible.append(item)
        return visible

    def _write_sources(self, values: list[dict[str, Any]]) -> None:
        self._ensure()
        atomic_write_json(self.sources_path, values)

    def register_source(self, payload: Mapping[str, Any], *, client: Any | None = None) -> dict[str, Any]:
        mode = str(payload.get("source_mode", "")).strip().upper()
        label = _safe_text(payload.get("label", ""), "label", 120)
        now = iso(self.clock())
        sources = self.list_sources()
        if mode == "CHANNEL":
            kind, token = normalize_channel_reference(str(payload.get("channel", "")))
            if kind == "id":
                channel_id = token
            else:
                api = _BoundedClient(self._client(client), 1)
                try:
                    response = api.get("channels", part="snippet", forHandle=token, maxResults=1)
                finally:
                    self._record_connection_usage(api)
                items = response.get("items", [])
                channel_id = str(items[0].get("id", "")) if items else ""
                if not CHANNEL_ID_RE.fullmatch(channel_id):
                    raise PublicDataError("PUBLIC_SOURCE_UNRESOLVED", "The public handle could not be resolved to a channel ID.", 404)
            source_id = deterministic_id("public_source", "CHANNEL", channel_id)
            record = {
                "source_id": source_id, "source_mode": mode, "label": label,
                "canonical_channel_id": channel_id, "canonical_query": None,
                "region_code": None, "relevance_language": None, "result_target": None,
                "shared_channel_reference": self.contracts.validate("shared_channel_reference", {
                    "schema_name": "shared_channel_reference",
                    "schema_version": CONTRACT_VERSION,
                    "studio_channel_id": source_id,
                    "channel_id": source_id,
                    "external_youtube_channel_id": channel_id,
                    "display_name": label,
                    "channel_classification": "COMPETITOR_CHANNEL",
                    "market": None,
                    "language": None,
                    "owning_domain": "research-system",
                    "lifecycle_status": "ACTIVE",
                    "created_at": now,
                    "validated_at": now,
                }),
            }
        elif mode == "MARKET_QUERY":
            query = re.sub(r"\s+", " ", _safe_text(payload.get("query", ""), "query", 240))
            region = str(payload.get("region_code", "US") or "US").strip().upper()
            language = str(payload.get("relevance_language", "en") or "en").strip().lower()
            target = int(payload.get("result_target", 10) or 10)
            if not re.fullmatch(r"[A-Z]{2}", region) or not re.fullmatch(r"[a-z]{2}", language) or not 1 <= target <= 50:
                raise PublicDataError("PUBLIC_SOURCE_INVALID", "Region, language, or bounded result target is invalid.")
            source_id = deterministic_id("public_source", "MARKET_QUERY", query.casefold(), region, language)
            record = {
                "source_id": source_id, "source_mode": mode, "label": label,
                "canonical_channel_id": None, "canonical_query": query,
                "region_code": region, "relevance_language": language, "result_target": target,
                "shared_channel_reference": None,
            }
        else:
            raise PublicDataError("PUBLIC_SOURCE_INVALID", "source_mode must be CHANNEL or MARKET_QUERY.")
        if any(item.get("source_id") == source_id for item in sources):
            raise PublicDataError("PUBLIC_SOURCE_DUPLICATE", "This canonical public source is already registered.", 409)
        record.update({
            "created_at": now, "updated_at": now, "active": True,
            "collection_defaults": {"request_budget": 20, "max_pages": 5, "max_results": record.get("result_target") or 50},
            "classification": "PUBLIC", "source_api": PUBLIC_API,
        })
        sources.append(record)
        self._write_sources(sources)
        return {"source": record}

    def _research_plans(self):
        from .research_plans import PublicResearchPlanService

        def source_lookup(source_id: str) -> dict[str, Any] | None:
            values = self.list_sources()
            if source_id == "":
                return {"__all__": values}
            return next((item for item in values if item.get("source_id") == source_id), None)

        return PublicResearchPlanService(
            self.root,
            clock=self.clock,
            source_lookup=source_lookup,
            dataset_lookup=self.dataset_detail,
            job_lookup=self.list_jobs,
        )

    def list_research_plans(self) -> list[dict[str, Any]]:
        return self._research_plans().list_plans()

    def get_research_plan(self, plan_id: str, revision: int | None = None) -> dict[str, Any]:
        return self._research_plans().get_plan(plan_id, revision)

    def save_research_plan(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._research_plans().create_or_update_draft(payload)

    def confirm_research_plan(self, plan_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._research_plans().confirm_plan(plan_id, payload)

    def discover_research_plan_candidates(
        self,
        payload: Mapping[str, Any],
        *,
        client: Any | None = None,
    ) -> dict[str, Any]:
        return self._research_plans().discover_candidates(
            payload,
            client=client,
            client_factory=self._client,
            record_usage=self._record_connection_usage,
        )

    def collect_from_research_plan(
        self,
        plan_id: str,
        *,
        revision: int | None = None,
        client: Any | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        plans = self._research_plans()
        plan = plans.require_confirmed_plan(plan_id, revision)
        scope = plan["collection_scope"]
        source_ids = [str(item) for item in scope.get("source_ids") or [scope["source_id"]]]
        if not set(source_ids).issubset({item["source_id"] for item in plan["selected_sources"]}):
            raise PublicDataError("PUBLIC_COLLECTION_PLAN_INVALID", "The confirmed plan does not include this collection source.", 409)
        plan_lineage = {
            "schema_name": "public_research_plan_lineage",
            "schema_version": "1.0.0",
            "plan_id": plan["plan_id"],
            "revision": plan["revision"],
            "title": plan["title"],
            "objective_type": plan["objective_type"],
            "objective_statement": plan["objective_statement"],
            "research_questions": plan["research_questions"],
            "source_selection_strategy": plan["source_selection_strategy"],
            "selected_sources": plan["selected_sources"],
            "requested_public_data_categories": plan["requested_public_data_categories"],
            "explicitly_excluded_categories": plan["explicitly_excluded_categories"],
            "collection_scope": plan["collection_scope"],
            "threshold_rule": plan["threshold_rule"],
            "intended_downstream_use": plan["intended_downstream_use"],
            "confirmed_at": plan["confirmed_at"],
            "no_analysis_declaration": plan["no_analysis_declaration"],
        }
        if len(source_ids) == 1:
            result = self.collect(
                source_ids[0],
                request_budget=scope["request_budget"],
                max_pages=scope["max_pages"],
                max_results=scope["max_results"],
                client=client,
                cancel_check=cancel_check,
                _plan_lineage=plan_lineage,
            )
        else:
            sources = {item["source_id"]: item for item in self.list_sources()}
            selected = [sources.get(source_id) for source_id in source_ids]
            if any(not item or item.get("source_mode") != "CHANNEL" for item in selected):
                raise PublicDataError(
                    "PUBLIC_COLLECTION_PLAN_INVALID",
                    "Multi-source plan collection supports selected channel sources only.",
                    409,
                )
            channel_ids = [str(item["canonical_channel_id"]) for item in selected if item]
            budget = int(scope["request_budget"])
            if len(channel_ids) >= budget:
                raise PublicDataError(
                    "PUBLIC_COLLECTION_BUDGET_EXCEEDED",
                    "The confirmed request budget cannot resolve and collect every selected channel.",
                    409,
                )
            batch = self.bulk_preview({"input_text": "\n".join(channel_ids), "input_format": "TEXT"})
            resolved = self.bulk_resolve(
                batch["batch_id"],
                request_budget=len(channel_ids),
                client=client,
            )
            resolution_requests = int(resolved.get("resolution", {}).get("official_request_count") or 0)
            remaining_budget = budget - resolution_requests
            threshold = scope.get("threshold_rule") or {}
            max_results = int(scope["max_results"])
            catalog_limit = "25" if max_results <= 25 else "50"
            result = self.bulk_collect(
                batch["batch_id"],
                {
                    "confirmation": "CONFIRM_BULK_PUBLIC_COLLECTION",
                    "catalog_limit": catalog_limit,
                    "request_budget": remaining_budget,
                    "max_pages": scope["max_pages"],
                    "include_playlists": False,
                    "minimum_public_views_enabled": True,
                    "minimum_public_views": int(threshold.get("value", 1000)),
                },
                client=client,
                plan_lineage=plan_lineage,
            )
            job = result["job"]
            job["resolution_request_count"] = resolution_requests
            job["official_request_count"] = int(job.get("official_request_count") or 0) + resolution_requests
            job["quota_units"] = int(job.get("quota_units") or 0) + resolution_requests
            job["request_budget"] = budget
            job["research_plan_id"] = plan["plan_id"]
            job["research_plan_revision"] = plan["revision"]
            job["research_objective"] = plan["objective_statement"]
            job["source_rationales"] = plan["selected_sources"]
            if isinstance(job.get("contract"), dict):
                job["contract"]["quota_report"]["units_requested"] = budget
                job["contract"]["quota_report"]["units_consumed"] = job["quota_units"]
            self._write_job(job)
            result["job"] = job
        job = result["job"]
        plans.mark_collecting(plan["plan_id"], plan["revision"], job["job_id"])
        finalized = plans.finalize_collection(plan["plan_id"], plan["revision"], job, result.get("dataset"))
        result["research_plan"] = finalized
        dataset_id = result.get("job", {}).get("result_dataset_id")
        if dataset_id:
            result["dataset"] = self.dataset_detail(dataset_id)
        return result

    def dataset_purpose(self, dataset_id: str) -> dict[str, Any]:
        return self._research_plans().dataset_purpose(dataset_id)

    def annotate_dataset_purpose(self, dataset_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._research_plans().annotate_dataset(dataset_id, payload)

    def list_jobs(self) -> list[dict[str, Any]]:
        return list(_json(self.jobs_path, []))

    def list_datasets(self) -> list[dict[str, Any]]:
        values = []
        dataset_root = self.root / "datasets"
        if not dataset_root.exists():
            return values
        for path in sorted(dataset_root.iterdir()):
            manifest = path / "manifest.json"
            if manifest.exists():
                values.append(_json(manifest, {}))
        return values

    def dataset_detail(self, dataset_id: str) -> dict[str, Any]:
        record = next((item for item in self.list_datasets() if item.get("dataset_id") == dataset_id), None)
        if record is None:
            raise PublicDataError("PUBLIC_DATASET_NOT_FOUND", "The public dataset was not found.", 404)
        path = self.root / "datasets" / dataset_id.replace(":", "_")
        coverage = _json(path / "coverage_report.json", {})
        plan_lineage = _json(path / "research_plan_lineage.json", None)
        return {
            "manifest": record,
            "coverage": coverage,
            "files": sorted(item.name for item in path.iterdir() if item.is_file()),
            "research_plan_lineage": plan_lineage,
            "purpose": self.dataset_purpose(dataset_id),
        }

    def _validate_records(self, manifest: dict[str, Any], channel_rows: list[dict[str, Any]], video_rows: list[dict[str, Any]], created: str) -> None:
        registry = SchemaRegistry.from_repository()
        for row in channel_rows:
            validate_instance(registry, "competitor_channel_record", row)
        for row in video_rows:
            validate_instance(registry, "competitor_video_record", row)
        self.contracts.validate("dataset_manifest", manifest)

    def _publish_dataset(self, *, source: dict[str, Any], job_id: str, collected_at: str, tables: dict[str, tuple[Sequence[str], Sequence[Mapping[str, Any]]]], channel_rows: list[dict[str, Any]], video_rows: list[dict[str, Any]], missing: list[str], coverage: dict[str, Any], parent_dataset_id: str | None, status: str, request_budget: int, plan_lineage: dict[str, Any] | None = None, extra_files: Mapping[str, bytes] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        dataset_id = deterministic_id("public_dataset", source["source_id"], job_id)
        target = self.root / "datasets" / dataset_id.replace(":", "_")
        if target.exists():
            raise PublicDataError("PUBLIC_DATASET_ID_COLLISION", "A public dataset with this identity already exists.", 409)
        created = collected_at
        validate_external_video_id_tables(tables, coverage)
        files: dict[str, bytes] = {name: _csv_bytes(fields, rows) for name, (fields, rows) in tables.items()}
        for name, content in (extra_files or {}).items():
            normalized_name = str(name).replace("\\", "/")
            if (
                not normalized_name
                or normalized_name.startswith("/")
                or ".." in normalized_name.split("/")
                or ":" in normalized_name.split("/", 1)[0]
                or normalized_name in files
            ):
                raise ValueError("Dataset extra-file path is not portable or is duplicated")
            files[normalized_name] = bytes(content)
        rows_by_table = {name: list(rows) for name, (_, rows) in tables.items()}
        dates = sorted({str(row.get("published_at"))[:10] for rows in rows_by_table.values() for row in rows if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", str(row.get("published_at") or ""))})
        snapshot_date = collected_at[:10]
        date_range = {"start_date": dates[0] if dates else snapshot_date, "end_date": dates[-1] if dates else snapshot_date}
        channel_ids = sorted({str(row.get("channel_id")) for rows in rows_by_table.values() for row in rows if str(row.get("channel_id") or "")})
        if source.get("canonical_channel_id"):
            channel_ids = [source["canonical_channel_id"]]
        canonical_channel_ids = channel_ids or [source["source_id"]]
        included_channels = [{"studio_channel_id": source["source_id"] if value == source.get("canonical_channel_id") else deterministic_id("public_channel", value), "channel_classification": "COMPETITOR_CHANNEL"} for value in canonical_channel_ids]
        row_count = sum(len(rows) for rows in rows_by_table.values())
        content_material = b"".join(name.encode("utf-8") + b"\0" + files[name] for name in sorted(files))
        missing_data = [{"category": reason, "status": "UNAVAILABLE", "reason": reason.replace("_", " ").title()} for reason in sorted(set(missing))]
        requested = list(coverage.get("requested_categories", [])) or ["public_identity"]
        category_keys = {
            "input_seeds": "input_seeds", "sources": "sources",
            "channel": "channels", "channel_metadata": "channels", "channel_statistics": "channels",
            "uploads": "playlist_items", "video_metadata": "videos", "video_statistics": "schema_valid_video_records",
            "playlists": "playlists", "playlist_metadata": "playlists", "playlist_membership": "playlist_items",
            "search_results": "search_results",
        }
        counts = coverage.get("collected_counts", {})
        collected_categories = [name for name in requested if int(counts.get(category_keys.get(name, ""), 0) or 0) > 0]
        if plan_lineage is not None:
            validate_no_secret_fields(plan_lineage)
            files["research_plan_lineage.json"] = json.dumps(plan_lineage, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        manifest = self.contracts.validate("dataset_manifest", {
            "schema_name": "dataset_manifest", "schema_version": CONTRACT_VERSION, "dataset_id": dataset_id,
            "producing_system": "research-system", "dataset_type": "MARKET_RESEARCH_DATASET",
            "included_channels": included_channels, "source_classifications": ["PUBLIC_YOUTUBE_DATA"], "data_access_classification": "PUBLIC",
            "data_categories": requested, "collection_period": {"start_date": snapshot_date, "end_date": snapshot_date}, "collected_at": collected_at,
            "data_date_range": date_range, "record_schema_id": "research_public_observation/1.0.0", "file_count": len(files) + 7,
            "row_count": row_count, "completeness_status": "COMPLETE" if status == "COMPLETED" else "PARTIAL" if row_count else "EMPTY",
            "freshness_status": "CURRENT", "missing_data": missing_data, "collection_job_ids": [job_id],
            "content_sha256": sha256_bytes(content_material), "integrity_status": "VERIFIED", "data_status": "ACTIVE", "parent_dataset_id": parent_dataset_id,
        })
        metric_rows = rows_by_table.get("videos.csv", []) + rows_by_table.get("channels.csv", [])
        metric_availability = []
        for field in ("views", "likes", "comments", "subscriber_count"):
            values = [row.get(field) for row in metric_rows if field in row]
            metric_availability.append({"category": field, "status": "COLLECTED" if any(value is not None and value != "" for value in values) else "UNAVAILABLE", "zero_value_count": sum(1 for value in values if value == 0)})
        channel_coverage = []
        for channel_id, included_channel in zip(canonical_channel_ids, included_channels):
            channel_videos = [
                row for row in rows_by_table.get("videos.csv", [])
                if str(row.get("channel_id") or "") == channel_id
            ]
            channel_rows_count = sum(
                1
                for rows in rows_by_table.values()
                for row in rows
                if str(row.get("channel_id") or "") == channel_id
            )
            channel_dates = sorted({
                str(row.get("published_at"))[:10]
                for row in channel_videos
                if re.fullmatch(
                    r"\d{4}-\d{2}-\d{2}.*",
                    str(row.get("published_at") or ""),
                )
            })
            channel_coverage.append({
                "studio_channel_id": included_channel["studio_channel_id"],
                "video_count": len(channel_videos),
                "date_range": {
                    "start_date": channel_dates[0] if channel_dates else snapshot_date,
                    "end_date": channel_dates[-1] if channel_dates else snapshot_date,
                },
                "row_count": channel_rows_count,
            })
        shared_coverage = self.contracts.validate("coverage_report", {
            "schema_name": "coverage_report", "schema_version": CONTRACT_VERSION, "coverage_report_id": deterministic_id("public_coverage", dataset_id),
            "dataset_id": dataset_id, "data_access_classification": "PUBLIC", "requested_data_categories": requested,
            "collected_data_categories": collected_categories, "unavailable_data_categories": sorted({item["category"] for item in missing_data}),
            "unsupported_data_categories": [], "permission_failures": [],
            "partial_collections": ([{"category": "request_budget", "reason": "The bounded request budget ended before all requested pages were collected."}] if coverage.get("budget_exhausted") else []),
            "channel_coverage": channel_coverage,
            "row_count": row_count, "freshness_status": "CURRENT", "metric_availability": metric_availability,
            "warnings": (["Hidden or unavailable public values remain missing and are not zero."] if missing_data else []), "collection_errors": [], "created_at": collected_at,
        })
        connection = _json(self.root / "connection.json", {})
        resumable = status in {"PARTIAL", "CANCELLED"}
        checkpoint = f"checkpoints/{job_id}.json" if resumable else None
        job_contract = self.contracts.validate("collection_job_record", {
            "schema_name": "collection_job_record", "schema_version": CONTRACT_VERSION, "collection_job_id": job_id, "owner_system": "research-system",
            "connection_ids": [connection.get("connection_id") or deterministic_id("public_connection", "youtube_data_api")],
            "selected_studio_channel_ids": [item["studio_channel_id"] for item in included_channels], "cohort_id": source["source_id"],
            "requested_date_range": {"start_date": snapshot_date, "end_date": snapshot_date}, "requested_data_categories": requested,
            "collection_mode": "FULL", "include_comments": False, "lifecycle_status": status, "created_at": collected_at,
            "started_at": collected_at, "completed_at": collected_at, "checkpoint_reference": checkpoint,
            "quota_report": {"status": "PARTIAL_QUOTA" if status == "PARTIAL" else "WITHIN_LIMIT", "units_requested": request_budget, "units_consumed": int(coverage.get("quota_units", 0)), "partial_result": resumable},
            "failure_summary": "Collection was cancelled by the owner." if status == "CANCELLED" else "Public resources were unavailable or the request budget ended." if status == "PARTIAL" else None, "result_dataset_ids": [dataset_id],
        })
        self._validate_records(manifest, channel_rows, video_rows, created)
        files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        files["coverage_report.json"] = json.dumps(shared_coverage, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        files["collection_job.json"] = json.dumps(job_contract, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        files["collection_technical.json"] = json.dumps(coverage, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        files["data_dictionary.csv"] = _csv_bytes(["table", "field", "meaning"], [{"table": name, "field": field, "meaning": "Public observation or explicit missing value."} for name, (fields, _) in tables.items() for field in fields])
        files["missing_data.csv"] = _csv_bytes(["resource_type", "resource_id", "status", "reason"], coverage.get("missing_rows", []))
        files["checksums.sha256"] = b""
        checks = [f"{hashlib.sha256(files[name]).hexdigest()}  {name}" for name in sorted(files) if name != "checksums.sha256"]
        files["checksums.sha256"] = ("\n".join(checks) + "\n").encode("utf-8")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix=dataset_id.replace(":", "_") + ".", dir=str(target.parent)))
        try:
            for name, content in files.items():
                atomic_write_bytes(temp / name, content)
            os.replace(temp, target)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        if checkpoint:
            atomic_write_json(self.root / checkpoint, {"job_id": job_id, "source_id": source["source_id"], "request_budget": request_budget, "resume_authorized": True})
        return manifest, job_contract

    def _channel_collection(self, api: _BoundedClient, source: dict[str, Any], max_pages: int, max_results: int, cancel_check: Callable[[], bool]) -> tuple[dict[str, tuple[Sequence[str], Sequence[Mapping[str, Any]]]], list[dict[str, Any]], list[dict[str, Any]], list[str], dict[str, Any]]:
        collected_at = iso(self.clock())
        cid = source["canonical_channel_id"]
        channel_response = api.get("channels", part="snippet,statistics,contentDetails", id=cid, maxResults=1)
        items = channel_response.get("items", [])
        if not items:
            raise PublicDataError("PUBLIC_CHANNEL_UNAVAILABLE", "The public channel was not returned by the official API.", 404)
        channel = items[0]
        uploads = str(channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads") or "")
        playlist_items: list[dict[str, Any]] = []
        token = None
        seen_tokens: set[str] = set()
        budget_exhausted = False
        for _ in range(max_pages):
            try:
                response = api.get("playlistItems", part="snippet,contentDetails", playlistId=uploads, maxResults=min(50, max_results), pageToken=token)
            except BudgetExhausted:
                budget_exhausted = True
                break
            api.pages += 1
            playlist_items.extend(response.get("items", []))
            token = response.get("nextPageToken")
            if not token or len(playlist_items) >= max_results:
                break
            if token in seen_tokens:
                budget_exhausted = True
                break
            seen_tokens.add(token)
        playlist_items = playlist_items[:max_results]
        video_ids = list(dict.fromkeys(
            str(item.get("contentDetails", {}).get("videoId", ""))
            for item in playlist_items
            if is_youtube_video_id(item.get("contentDetails", {}).get("videoId"))
        ))[:max_results]
        videos_payload: list[dict[str, Any]] = []
        for index in range(0, len(video_ids), 50):
            try:
                response = api.get("videos", part="snippet,contentDetails,statistics", id=",".join(video_ids[index:index + 50]))
            except BudgetExhausted:
                budget_exhausted = True
                break
            videos_payload.extend(response.get("items", []))
        playlists: list[dict[str, Any]] = []
        playlist_memberships: list[dict[str, Any]] = []
        playlist_token = None
        playlist_seen_tokens: set[str] = set()
        for _ in range(max_pages):
            try:
                response = api.get("playlists", part="snippet,contentDetails", channelId=cid, maxResults=min(50, max_results), pageToken=playlist_token)
            except BudgetExhausted:
                budget_exhausted = True
                break
            api.pages += 1
            playlists.extend(response.get("items", []))
            playlist_token = response.get("nextPageToken")
            if not playlist_token or len(playlists) >= max_results:
                break
            if playlist_token in playlist_seen_tokens:
                budget_exhausted = True
                break
            playlist_seen_tokens.add(playlist_token)
        playlists = playlists[:max_results]
        for playlist in playlists:
            playlist_id = str(playlist.get("id") or "")
            if not playlist_id:
                continue
            try:
                response = api.get("playlistItems", part="snippet,contentDetails", playlistId=playlist_id, maxResults=min(50, max_results))
            except BudgetExhausted:
                budget_exhausted = True
                break
            playlist_memberships.extend(response.get("items", []))
        returned = {str(item.get("id")): item for item in videos_payload}
        missing_rows = [{"resource_type": "video", "resource_id": video_id, "status": "UNAVAILABLE", "reason": "DELETED_OR_PRIVATE"} for video_id in video_ids if video_id not in returned]
        channel_stats = channel.get("statistics", {})
        channel_record = {
            "schema_name": "competitor_channel_record", "schema_version": "1.0.0", "created_at": collected_at,
            "competitor_id": source["source_id"], "youtube_channel_id": cid, "channel_name": channel.get("snippet", {}).get("title") or cid,
            "channel_url": f"https://www.youtube.com/channel/{cid}", "collected_at": collected_at,
            "subscriber_count": None if channel_stats.get("hiddenSubscriberCount") else _public_stat(channel_stats, "subscriberCount"),
            "hidden_subscriber_count": bool(channel_stats.get("hiddenSubscriberCount", False)),
            "provenance": [{"source_id": source["source_id"], "source_type": PUBLIC_API, "observed_at": collected_at}],
        }
        total_video_count = _public_stat(channel_stats, "videoCount")
        if total_video_count is not None:
            channel_record["total_video_count"] = total_video_count
        if channel_record["hidden_subscriber_count"]:
            missing_rows.append({"resource_type": "channel", "resource_id": cid, "status": "HIDDEN", "reason": "PUBLIC_SUBSCRIBER_COUNT_HIDDEN"})
        elif channel_record["subscriber_count"] is None:
            missing_rows.append({"resource_type": "channel", "resource_id": cid, "status": "MISSING", "reason": "PUBLIC_SUBSCRIBER_COUNT_UNAVAILABLE"})
        video_records: list[dict[str, Any]] = []
        video_csv: list[dict[str, Any]] = []
        for item in videos_payload:
            record, csv_row, row_missing = _video_observation(item, cid, collected_at)
            video_csv.append(csv_row)
            missing_rows.extend(row_missing)
            if record is not None:
                video_records.append(record)
        channel_csv = [{"channel_id": cid, "title": channel_record["channel_name"], "published_at": channel.get("snippet", {}).get("publishedAt", ""), "subscriber_count": channel_record["subscriber_count"], "subscriber_state": "HIDDEN" if channel_record["hidden_subscriber_count"] else "PUBLIC_OR_MISSING", "view_count": _public_stat(channel_stats, "viewCount"), "video_count": channel_record.get("total_video_count"), "collected_at": channel_record["collected_at"], "source_api": PUBLIC_API}]
        membership_rows: list[dict[str, Any]] = []
        membership_keys: set[tuple[str, str, int | None]] = set()
        for item in [*playlist_items, *playlist_memberships]:
            playlist_id = str(item.get("snippet", {}).get("playlistId") or uploads)
            video_id = str(item.get("contentDetails", {}).get("videoId") or "")
            if not is_youtube_video_id(video_id):
                continue
            position = _safe_int(item.get("snippet", {}).get("position"))
            key = (playlist_id, video_id, position)
            if not video_id or key in membership_keys:
                continue
            membership_keys.add(key)
            membership_rows.append({"playlist_id": playlist_id, "video_id": video_id, "position": position, "collected_at": collected_at, "source_api": PUBLIC_API})
        tables = {
            "sources.csv": (["source_id", "source_mode", "label", "canonical_channel_id", "canonical_query", "region_code", "relevance_language"], [source]),
            "channels.csv": (list(channel_csv[0].keys()), channel_csv),
            "channel_statistics_snapshots.csv": (["snapshot_at", "channel_id", "subscriber_count", "view_count", "video_count", "subscriber_state", "source_api"], [{"snapshot_at": channel_record["collected_at"], "channel_id": cid, "subscriber_count": channel_record["subscriber_count"], "view_count": _public_stat(channel_stats, "viewCount"), "video_count": channel_record["total_video_count"], "subscriber_state": "HIDDEN" if channel_record["hidden_subscriber_count"] else "PUBLIC_OR_MISSING", "source_api": PUBLIC_API}]),
            "videos.csv": (list(video_csv[0].keys()) if video_csv else ["video_id", "channel_id", "title", "published_at", "duration_seconds", "views", "likes", "comments", "thumbnail_url", "collected_at", "source_api"], video_csv),
            "video_statistics_snapshots.csv": (["snapshot_at", "video_id", "views", "likes", "comments", "source_api"], [{"snapshot_at": row["collected_at"], "video_id": row["video_id"], "views": row["public_metrics"]["views"], "likes": row["public_metrics"]["likes"], "comments": row["public_metrics"]["comments"], "source_api": PUBLIC_API} for row in video_records]),
            "playlists.csv": (["playlist_id", "channel_id", "title", "published_at", "item_count", "collected_at", "source_api"], [{"playlist_id": str(item.get("id") or ""), "channel_id": cid, "title": str(item.get("snippet", {}).get("title") or ""), "published_at": str(item.get("snippet", {}).get("publishedAt") or ""), "item_count": _safe_int(item.get("contentDetails", {}).get("itemCount")), "collected_at": collected_at, "source_api": PUBLIC_API} for item in playlists if item.get("id")]),
            "playlist_items.csv": (["playlist_id", "video_id", "position", "collected_at", "source_api"], membership_rows),
        }
        coverage = {"schema_name": "public_coverage_report", "schema_version": "1.0.0", "source_id": source["source_id"], "dataset_access": "PUBLIC", "requested_categories": ["channel", "channel_statistics", "uploads", "video_metadata", "video_statistics", "playlists", "playlist_membership"], "not_requested_categories": ["comments", "media", "captions", "transcripts", "private_analytics"], "collected_counts": {"channels": 1, "videos": len(video_csv), "schema_valid_video_records": len(video_records), "playlists": len(playlists), "playlist_items": len(membership_rows)}, "missing_counts": {"unavailable_values": len(missing_rows)}, "pagination_complete": bool(token is None and playlist_token is None and not budget_exhausted), "budget_exhausted": budget_exhausted, "snapshot_at": channel_record["collected_at"], "api_freshness": channel_record["collected_at"], "official_request_count": api.requests, "quota_units": api.quota_units, "retry_count": api.retries, "pages": api.pages, "missing_rows": missing_rows}
        return tables, [channel_record], video_records, [row["reason"] for row in missing_rows], coverage

    def _search_collection(self, api: _BoundedClient, source: dict[str, Any], max_pages: int, max_results: int) -> tuple[dict[str, tuple[Sequence[str], Sequence[Mapping[str, Any]]]], list[dict[str, Any]], list[dict[str, Any]], list[str], dict[str, Any]]:
        collected_at = iso(self.clock())
        results: list[dict[str, Any]] = []
        token = None
        seen_tokens: set[str] = set()
        budget_exhausted = False
        for _ in range(max_pages):
            try:
                payload = api.get("search", part="snippet", q=source["canonical_query"], order="relevance", regionCode=source["region_code"], relevanceLanguage=source["relevance_language"], maxResults=min(50, max_results), pageToken=token)
            except BudgetExhausted:
                budget_exhausted = True
                break
            api.pages += 1
            results.extend(payload.get("items", []))
            token = payload.get("nextPageToken")
            if not token or len(results) >= max_results:
                break
            if token in seen_tokens:
                budget_exhausted = True
                break
            seen_tokens.add(token)
        results = results[:max_results]
        video_ids = [
            str(item.get("id", {}).get("videoId", ""))
            for item in results
            if is_youtube_video_id(item.get("id", {}).get("videoId"))
        ]
        videos: list[dict[str, Any]] = []
        try:
            if video_ids:
                videos = api.get("videos", part="snippet,statistics,contentDetails", id=",".join(video_ids[:50])).get("items", [])
        except BudgetExhausted:
            budget_exhausted = True
        channel_ids = list(dict.fromkeys(
            str(item.get("id", {}).get("channelId") or item.get("snippet", {}).get("channelId") or "")
            for item in results
            if item.get("id", {}).get("channelId") or item.get("snippet", {}).get("channelId")
        ))[:50]
        channel_payload: list[dict[str, Any]] = []
        try:
            if channel_ids:
                channel_payload = api.get("channels", part="snippet,statistics", id=",".join(channel_ids)).get("items", [])
        except BudgetExhausted:
            budget_exhausted = True
        playlist_ids = list(dict.fromkeys(str(item.get("id", {}).get("playlistId") or "") for item in results if item.get("id", {}).get("playlistId")))[:50]
        playlist_payload: list[dict[str, Any]] = []
        try:
            if playlist_ids:
                playlist_payload = api.get("playlists", part="snippet,contentDetails", id=",".join(playlist_ids)).get("items", [])
        except BudgetExhausted:
            budget_exhausted = True
        video_records: list[dict[str, Any]] = []
        video_csv: list[dict[str, Any]] = []
        missing_rows: list[dict[str, str]] = []
        for item in videos:
            record, csv_row, row_missing = _video_observation(item, "", collected_at)
            video_csv.append(csv_row)
            missing_rows.extend(row_missing)
            if record is not None:
                video_records.append(record)
        returned_ids = {row["video_id"] for row in video_csv}
        for video_id in video_ids:
            if video_id not in returned_ids:
                missing_rows.append({"resource_type": "video", "resource_id": video_id, "status": "UNAVAILABLE", "reason": "DELETED_OR_PRIVATE"})
        channel_records: list[dict[str, Any]] = []
        channel_csv: list[dict[str, Any]] = []
        for item in channel_payload:
            record, csv_row, row_missing = _channel_observation(item, source["source_id"], collected_at)
            channel_csv.append(csv_row)
            missing_rows.extend(row_missing)
            if record is not None:
                channel_records.append(record)
        returned_channel_ids = {row["channel_id"] for row in channel_csv}
        for channel_id in channel_ids:
            if channel_id not in returned_channel_ids:
                missing_rows.append({"resource_type":"channel","resource_id":channel_id,"status":"UNAVAILABLE","reason":"PUBLIC_CHANNEL_UNAVAILABLE"})
        playlist_rows = [{"playlist_id":str(item.get("id") or ""),"channel_id":str(item.get("snippet",{}).get("channelId") or ""),"title":str(item.get("snippet",{}).get("title") or ""),"published_at":str(item.get("snippet",{}).get("publishedAt") or ""),"item_count":_safe_int(item.get("contentDetails",{}).get("itemCount")),"collected_at":collected_at,"source_api":PUBLIC_API} for item in playlist_payload if item.get("id")]
        search_rows=[{"result_position":index+1,"resource_type":str(item.get("id",{}).get("kind") or "video"),"resource_id":str(item.get("id",{}).get("videoId") or item.get("id",{}).get("channelId") or item.get("id",{}).get("playlistId") or ""),"title":str(item.get("snippet",{}).get("title") or ""),"channel_id":str(item.get("snippet",{}).get("channelId") or ""),"published_at":str(item.get("snippet",{}).get("publishedAt") or ""),"thumbnail_url":str((item.get("snippet",{}).get("thumbnails") or {}).get("default",{}).get("url") or ""),"collected_at":collected_at,"source_api":PUBLIC_API} for index,item in enumerate(results)]
        tables={"sources.csv":(["source_id","source_mode","label","canonical_channel_id","canonical_query","region_code","relevance_language"],[source]),"search_results.csv":(list(search_rows[0].keys()) if search_rows else ["result_position","resource_type","resource_id","title","channel_id","published_at","thumbnail_url","collected_at","source_api"],search_rows),"channels.csv":(list(channel_csv[0].keys()) if channel_csv else ["channel_id","title","published_at","subscriber_count","subscriber_state","view_count","video_count","collected_at","source_api"],channel_csv),"videos.csv":(list(video_csv[0].keys()) if video_csv else ["video_id","channel_id","title","published_at","duration_seconds","views","likes","comments","thumbnail_url","collected_at","source_api"],video_csv),"video_statistics_snapshots.csv":(["snapshot_at","video_id","views","likes","comments","source_api"],[{"snapshot_at":r["collected_at"],"video_id":r["video_id"],"views":r["public_metrics"]["views"],"likes":r["public_metrics"]["likes"],"comments":r["public_metrics"]["comments"],"source_api":PUBLIC_API} for r in video_records]),"playlists.csv":(list(playlist_rows[0].keys()) if playlist_rows else ["playlist_id","channel_id","title","published_at","item_count","collected_at","source_api"],playlist_rows)}
        coverage={"schema_name":"public_coverage_report","schema_version":"1.0.0","source_id":source["source_id"],"dataset_access":"PUBLIC","requested_categories":["search_results","channel_metadata","channel_statistics","video_metadata","video_statistics","playlist_metadata"],"not_requested_categories":["comments","playlist_membership","media","captions","transcripts","private_analytics"],"collected_counts":{"search_results":len(search_rows),"channels":len(channel_csv),"schema_valid_channel_records":len(channel_records),"videos":len(video_csv),"schema_valid_video_records":len(video_records),"playlists":len(playlist_rows)},"missing_counts":{"unavailable_values":len(missing_rows)},"pagination_complete":bool(token is None and not budget_exhausted),"budget_exhausted":budget_exhausted,"snapshot_at":collected_at,"api_freshness":collected_at,"official_request_count":api.requests,"quota_units":api.quota_units,"retry_count":api.retries,"pages":api.pages,"missing_rows":missing_rows}
        return tables, channel_records, video_records, [row["reason"] for row in missing_rows], coverage

    def _job_state_contract(self, source: dict[str, Any], job_id: str, started: datetime, status: str, budget: int, *, requests: int = 0, failure: str | None = None) -> dict[str, Any]:
        timestamp = iso(started)
        categories = ["channel", "channel_statistics", "uploads", "video_metadata", "video_statistics", "playlists", "playlist_membership"] if source["source_mode"] == "CHANNEL" else ["search_results", "video_metadata", "video_statistics"]
        connection = _json(self.root / "connection.json", {})
        return self.contracts.validate("collection_job_record", {
            "schema_name":"collection_job_record","schema_version":CONTRACT_VERSION,"collection_job_id":job_id,"owner_system":"research-system",
            "connection_ids":[connection.get("connection_id") or deterministic_id("public_connection", "youtube_data_api")],"selected_studio_channel_ids":[source["source_id"]],"cohort_id":source["source_id"],
            "requested_date_range":{"start_date":timestamp[:10],"end_date":timestamp[:10]},"requested_data_categories":categories,"collection_mode":"FULL","include_comments":False,
            "lifecycle_status":status,"created_at":timestamp,"started_at":timestamp,"completed_at":iso(self.clock()) if status in {"FAILED","CANCELLED"} else None,"checkpoint_reference":None,
            "quota_report":{"status":"UNKNOWN" if status == "FAILED" else "WITHIN_LIMIT","units_requested":budget,"units_consumed":requests,"partial_result":False},
            "failure_summary":failure,"result_dataset_ids":[],
        })

    def collect(
        self,
        source_id: str,
        *,
        request_budget: int | None = None,
        max_pages: int | None = None,
        max_results: int | None = None,
        client: Any | None = None,
        cancel_check: Callable[[], bool] | None = None,
        _resume_checkpoint: Mapping[str, Any] | None = None,
        _plan_lineage: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        source = next((item for item in self.list_sources() if item.get("source_id") == source_id), None)
        if source is None:
            raise PublicDataError("PUBLIC_SOURCE_NOT_FOUND", "The public source was not found.", 404)
        try:
            budget = int(request_budget or source["collection_defaults"]["request_budget"])
            pages = int(max_pages or source["collection_defaults"]["max_pages"])
            results = int(max_results or source["collection_defaults"]["max_results"])
        except (TypeError, ValueError) as exc:
            raise PublicDataError("PUBLIC_COLLECTION_LIMIT_INVALID", "Collection limits must be whole numbers.") from exc
        if not 1 <= budget <= 100 or not 1 <= pages <= 50 or not 1 <= results <= 50:
            raise PublicDataError("PUBLIC_COLLECTION_LIMIT_INVALID", "Collection limits are outside the bounded range.")
        prior_requests = int((_resume_checkpoint or {}).get("official_request_count") or 0)
        prior_retries = int((_resume_checkpoint or {}).get("retry_count") or 0)
        prior_quota = int((_resume_checkpoint or {}).get("quota_units") or 0)
        run_budget = budget - prior_requests
        if run_budget < 1:
            raise PublicDataError(
                "PUBLIC_COLLECTION_BUDGET_EXHAUSTED",
                "The original owner-approved request budget has no remaining capacity.",
                409,
            )
        started = self.clock()
        job_id = generated_run_id("public_collection", started)
        cancel_event = threading.Event()
        self._cancel_events[job_id] = cancel_event
        combined_cancel = lambda: cancel_event.is_set() or bool(cancel_check and cancel_check())
        running_contract = self._job_state_contract(source, job_id, started, "RUNNING", budget)
        parent = next((item.get("result_dataset_id") for item in reversed(self.list_jobs()) if item.get("source_id") == source_id and item.get("result_dataset_id")), None)
        progress: dict[str, Any] = {
            "phase": "STARTING", "official_request_count": prior_requests, "retry_count": prior_retries,
            "quota_units": prior_quota, "pages": int((_resume_checkpoint or {}).get("pages") or 0),
            "resource_counts": dict((_resume_checkpoint or {}).get("resource_counts") or {"channels": 0, "videos": 0, "playlists": 0, "playlist_items": 0}),
            "hidden_count": 0, "unavailable_count": 0, "deleted_private_count": 0,
            "last_successful_cursor": (_resume_checkpoint or {}).get("next_page_token"),
            "completed_page_marker": (_resume_checkpoint or {}).get("completed_page_marker"),
            "completed_resource_ids": list((_resume_checkpoint or {}).get("completed_resource_ids") or []),
            "snapshot_timestamp": iso(started), "counter_history_complete": True,
        }
        job: dict[str, Any] = {
            "job_id": job_id, "source_id": source_id, "source_label": source["label"], "source_mode": source["source_mode"],
            "collection_type": "PUBLIC_SNAPSHOT", "status": "RUNNING", "phase": "STARTING",
            "requested_categories": running_contract["requested_data_categories"], "request_budget": budget,
            "max_pages": pages, "max_results": results, "official_request_count": prior_requests, "quota_units": prior_quota,
            "retry_count": prior_retries, "pages": progress["pages"], "resource_counts": dict(progress["resource_counts"]),
            "hidden_count": 0, "unavailable_count": 0, "deleted_private_count": 0,
            "started_at": iso(started), "updated_at": iso(started), "completed_at": None,
            "checkpoint_available": False, "resumable": False, "counter_history_complete": True,
            "result_dataset_id": None, "failure_code": None, "failure_summary": "", "diagnostic_id": None,
            "parent_dataset_id": parent, "resume_of_job_id": (_resume_checkpoint or {}).get("job_id"),
            "audit_history": [{"event": "JOB_STARTED", "status": "RUNNING", "at": iso(started)}],
            "contract": running_contract,
        }
        self._write_job(job)
        self._active_jobs.add(job_id)
        api: _BoundedClient | None = None
        finalized = False
        try:
            api = _BoundedClient(
                self._client(client), run_budget, combined_cancel,
                lambda resource, params, response, bounded, **info: self._progress_callback(
                    job=job, progress=progress, resource=resource, params=params, response=response, api=bounded, **info
                ),
                request_offset=prior_requests,
                retry_offset=prior_retries,
                quota_offset=prior_quota,
            )
            api.pages = int((_resume_checkpoint or {}).get("pages") or 0)
            job.update({"phase": "REQUESTING", "updated_at": iso(self.clock())})
            self._write_job(job)
            try:
                if source["source_mode"] == "CHANNEL":
                    tables, channels, videos, missing, coverage = self._channel_collection(api, source, pages, results, combined_cancel)
                else:
                    tables, channels, videos, missing, coverage = self._search_collection(api, source, pages, results)
                status = "PARTIAL" if coverage["budget_exhausted"] or missing else "COMPLETED"
            except (BudgetExhausted, CollectionCancelled) as exc:
                categories = running_contract["requested_data_categories"]
                tables, channels, videos, missing, coverage = (
                    {"sources.csv": (["source_id"], [source])}, [], [],
                    ["COLLECTION_CANCELLED" if isinstance(exc, CollectionCancelled) else "REQUEST_BUDGET_EXHAUSTED"],
                    {
                        "schema_name": "public_coverage_report", "schema_version": "1.0.0", "source_id": source_id,
                        "dataset_access": "PUBLIC", "requested_categories": categories, "collected_counts": {},
                        "missing_counts": {"collection_stopped": 1}, "pagination_complete": False,
                        "budget_exhausted": isinstance(exc, BudgetExhausted), "snapshot_at": iso(self.clock()),
                        "api_freshness": iso(self.clock()), "official_request_count": api.requests,
                        "quota_units": api.quota_units, "retry_count": api.retries, "pages": api.pages, "missing_rows": [],
                    },
                )
                status = "CANCELLED" if isinstance(exc, CollectionCancelled) else "PARTIAL"
            progress.update({
                "phase": "DATASET_PUBLICATION", "pages": coverage.get("pages", api.pages),
                "resource_counts": dict(coverage.get("collected_counts", {})),
                "snapshot_timestamp": coverage.get("snapshot_at"),
                "hidden_count": sum(1 for row in coverage.get("missing_rows", []) if row.get("status") == "HIDDEN"),
                "unavailable_count": sum(1 for row in coverage.get("missing_rows", []) if row.get("status") in {"UNAVAILABLE", "MISSING"}),
                "deleted_private_count": sum(1 for row in coverage.get("missing_rows", []) if row.get("reason") == "DELETED_OR_PRIVATE"),
                "last_successful_cursor": None,
            })
            job.update({
                "phase": progress["phase"], "updated_at": iso(self.clock()), "pages": progress["pages"],
                "resource_counts": dict(progress["resource_counts"]), "hidden_count": progress["hidden_count"],
                "unavailable_count": progress["unavailable_count"], "deleted_private_count": progress["deleted_private_count"],
            })
            self._write_checkpoint(job=job, progress=progress)
            job["checkpoint_available"] = True
            self._write_job(job)
            try:
                manifest, job_contract = self._publish_dataset(
                    source=source, job_id=job_id, collected_at=coverage["snapshot_at"], tables=tables,
                    channel_rows=channels, video_rows=videos, missing=missing, coverage=coverage,
                    parent_dataset_id=parent, status=status, request_budget=budget,
                    plan_lineage=dict(_plan_lineage) if _plan_lineage else None,
                )
            except Exception as exc:
                failed_job, diagnostic_id = self._finalize_job_failure(
                    job=job, progress=progress, error=exc, phase="DATASET_PUBLICATION"
                )
                finalized = True
                raise PublicDataError(
                    "PUBLIC_DATASET_PUBLICATION_FAILED",
                    f"Public dataset publication failed safely. Job {failed_job['job_id']}; diagnostic {diagnostic_id}.",
                    502,
                ) from exc
            if status in {"PARTIAL", "CANCELLED"}:
                self._write_checkpoint(job=job, progress=progress)
            elif self._checkpoint_path(job_id).exists():
                self._checkpoint_path(job_id).unlink()
            job.update({
                "status": status, "phase": "COMPLETE", "updated_at": iso(self.clock()), "completed_at": iso(self.clock()),
                "checkpoint_available": status in {"PARTIAL", "CANCELLED"}, "resumable": status in {"PARTIAL", "CANCELLED"},
                "counter_history_complete": True, "official_request_count": api.requests, "quota_units": api.quota_units,
                "retry_count": api.retries, "pages": coverage.get("pages", api.pages),
                "resource_counts": dict(coverage.get("collected_counts", {})),
                "hidden_count": progress["hidden_count"], "unavailable_count": progress["unavailable_count"],
                "deleted_private_count": progress["deleted_private_count"], "result_dataset_id": manifest["dataset_id"],
                "failure_code": None, "failure_summary": "", "diagnostic_id": None,
                "audit_history": list(job.get("audit_history") or []) + [{
                    "event": "DATASET_PUBLISHED", "status": status, "at": iso(self.clock()), "dataset_id": manifest["dataset_id"],
                }],
            })
            if _plan_lineage:
                job["research_plan_id"] = _plan_lineage.get("plan_id")
                job["research_plan_revision"] = _plan_lineage.get("revision")
                job["research_objective"] = _plan_lineage.get("objective_statement")
                job["source_rationales"] = _plan_lineage.get("selected_sources", [])
            self._write_job(job)
            finalized = True
            return {"job": job, "dataset": self.dataset_detail(manifest["dataset_id"])}
        except PublicDataError as exc:
            if not finalized:
                self._finalize_job_failure(job=job, progress=progress, error=exc, phase=job.get("phase", "REQUESTING"))
            raise
        except Exception as exc:
            failed_job, diagnostic_id = self._finalize_job_failure(
                job=job, progress=progress, error=exc, phase=job.get("phase", "REQUESTING")
            )
            finalized = True
            raise PublicDataError(
                "PUBLIC_COLLECTION_FAILED",
                f"The public collection failed safely. Job {failed_job['job_id']}; diagnostic {diagnostic_id}.",
                502,
            ) from exc
        finally:
            if api is not None:
                self._record_connection_usage(api)
            self._cancel_events.pop(job_id, None)
            self._active_jobs.discard(job_id)

    def _write_job(self, job: dict[str, Any]) -> None:
        jobs = self.list_jobs()
        jobs = [item for item in jobs if item.get("job_id") != job.get("job_id")]
        jobs.append(job)
        self._ensure()
        atomic_write_json(self.jobs_path, jobs)

    def cancel(self, job_id: str) -> dict[str, Any]:
        event = self._cancel_events.get(job_id)
        if event is None:
            raise PublicDataError("PUBLIC_COLLECTION_NOT_RUNNING", "The collection is not currently running.", 409)
        event.set()
        return {"job_id": job_id, "cancellation_requested": True}

    def bulk_preview(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        from .bulk import BulkPublicDataService

        return BulkPublicDataService(self).preview(payload)

    def bulk_resolve(
        self,
        batch_id: str,
        *,
        request_budget: int = 25,
        client: Any | None = None,
    ) -> dict[str, Any]:
        from .bulk import BulkPublicDataService

        return BulkPublicDataService(self).resolve(
            batch_id,
            request_budget=request_budget,
            client=client,
        )

    def bulk_collect(
        self,
        batch_id: str,
        payload: Mapping[str, Any],
        *,
        client: Any | None = None,
        plan_lineage: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        from .bulk import BulkPublicDataService

        return BulkPublicDataService(self).collect(
            batch_id,
            payload,
            client=client,
            plan_lineage=plan_lineage,
        )

    def list_bulk_batches(self) -> list[dict[str, Any]]:
        from .bulk import BulkPublicDataService

        return BulkPublicDataService(self).list_batches()

    def bulk_batch_detail(self, batch_id: str) -> dict[str, Any]:
        from .bulk import BulkPublicDataService

        return BulkPublicDataService(self).detail(batch_id)

    def replay_bulk_publication(self, job_id: str) -> dict[str, Any]:
        from .bulk import BulkPublicDataService

        return BulkPublicDataService(self).replay_publication(job_id)

    def resume(self, job_id: str, *, client: Any | None = None) -> dict[str, Any]:
        job = next((item for item in self.list_jobs() if item.get("job_id") == job_id), None)
        if job is not None and job.get("collection_type") == "BULK_PUBLIC_URL_SEED":
            from .bulk import BulkPublicDataService

            return BulkPublicDataService(self).resume(job_id, client=client)
        if job is None or not job.get("resumable"):
            raise PublicDataError("PUBLIC_COLLECTION_NOT_RESUMABLE", "The collection has no owner-resumable checkpoint.", 409)
        checkpoint = _json(self.root / "checkpoints" / f"{job_id}.json", {})
        if not checkpoint.get("resume_authorized") or checkpoint.get("source_id") != job.get("source_id"):
            raise PublicDataError("PUBLIC_COLLECTION_CHECKPOINT_INVALID", "The collection checkpoint is unavailable or invalid.", 409)
        return self.collect(
            job["source_id"],
            request_budget=job["request_budget"],
            max_pages=job.get("max_pages"),
            max_results=job.get("max_results"),
            client=client,
            _resume_checkpoint=checkpoint,
        )

    def export(self, dataset_ids: Sequence[str]) -> dict[str, Any]:
        selected = list(dict.fromkeys(str(item) for item in dataset_ids if str(item).strip()))
        if not selected:
            raise PublicDataError("PUBLIC_EXPORT_SELECTION_REQUIRED", "Select at least one public dataset.")
        details = [self.dataset_detail(item) for item in selected]
        export_id = deterministic_id("public_export", *selected)
        existing = next((item for item in _json(self.exports_path, []) if item.get("export_id") == export_id), None)
        if existing:
            return existing
        created = iso(self.clock())
        files: dict[str, bytes] = {}
        bulk_thresholds: list[dict[str, Any]] = []
        bulk_limits: list[dict[str, Any]] = []
        owner_seeded = False
        for detail in details:
            dataset_id = detail["manifest"]["dataset_id"]
            dataset_root = self.root / "datasets" / dataset_id.replace(":", "_")
            prefix = "" if len(details) == 1 else f"datasets/{dataset_id.replace(':', '_')}/"
            owner_seeded = owner_seeded or "input_seeds.csv" in detail["files"]
            if "collection_technical.json" in detail["files"]:
                technical = _json(dataset_root / "collection_technical.json", {})
                if isinstance(technical.get("threshold"), Mapping):
                    bulk_thresholds.append(dict(technical["threshold"]))
                if isinstance(technical.get("collection_limits"), Mapping):
                    bulk_limits.append(dict(technical["collection_limits"]))
            for name in detail["files"]:
                if name == "checksums.sha256":
                    continue
                export_name = prefix + ("dataset_manifest.json" if name == "manifest.json" else name)
                files[export_name] = (dataset_root / name).read_bytes()
        threshold_lines = []
        for threshold in bulk_thresholds:
            if threshold.get("enabled"):
                threshold_lines.append(
                    f"- Full video records were included only when public viewCount was strictly greater than {threshold.get('minimum_public_views')}."
                )
            else:
                threshold_lines.append("- The owner disabled the absolute public-view inclusion threshold.")
        seeded_line = (
            "- The corpus originated from owner-provided public channel and video seeds.\n"
            "- Direct-video and channel-catalog lineage remain distinguishable.\n"
            if owner_seeded else ""
        )
        boundary_lines = []
        for limits in bulk_limits:
            if limits.get("catalog_limit") == "100":
                boundary_lines.append("- Each approved channel was bounded to its latest 100 upload candidates.")
            if limits.get("approved_channel_seed_count") is not None:
                boundary_lines.append(
                    f"- The collection used {limits.get('approved_channel_seed_count')} owner-supplied public channel seeds."
                )
            if limits.get("include_playlists") is False:
                boundary_lines.append("- Public playlist expansion was disabled.")
        guide_text = (
            "# Research Public Data Pack\n\n"
            "Values are timestamped public observations collected through the official YouTube Data API.\n"
            f"{seeded_line}"
            "- Hidden or missing public statistics are not zero.\n"
            "- No private competitor analytics are included.\n"
            "- No transcripts or media are included.\n"
            "- No analysis, scoring, outlier classification, or recommendation was performed.\n"
            + ("\n".join(threshold_lines) + "\n" if threshold_lines else "")
            + ("\n".join(dict.fromkeys(boundary_lines)) + "\n" if boundary_lines else "")
            + "- Passing an absolute public-view threshold does not prove that a video is viral or an outlier.\n"
            "- External analysis should consider publication age, channel scale, format, and peer-video distribution.\n"
            "- External ChatGPT outputs are analysis or generated content, not canonical source evidence.\n"
        )
        guide = guide_text.encode("utf-8")
        files["AI_ANALYSIS_GUIDE.md"] = guide
        files["README.md"] = b"Research public observations only. No private analytics or media are included.\n"
        checks = "\n".join(f"{hashlib.sha256(files[name]).hexdigest()}  {name}" for name in sorted(files)) + "\n"
        files["checksums.sha256"] = checks.encode("utf-8")
        validate_external_video_id_files(files)
        _assert_export_safe(files)
        role_map = {"README.md":"README","AI_ANALYSIS_GUIDE.md":"ANALYSIS_GUIDE","data_dictionary.csv":"DATA_DICTIONARY","coverage_report.json":"COVERAGE_REPORT","checksums.sha256":"CHECKSUMS","channels.csv":"CHANNEL_INDEX","videos.csv":"VIDEO_INDEX","missing_data.csv":"MISSING_DATA_REPORT","input_seeds.csv":"DATA","input_errors.csv":"MISSING_DATA_REPORT","channel_statistics_snapshots.csv":"DATA","video_statistics_snapshots.csv":"DATA"}
        manifests = [detail["manifest"] for detail in details]
        descriptors = []
        for name, data in sorted(files.items()):
            base = name.rsplit("/", 1)[-1]
            descriptor = self.contracts.validate("portable_file_descriptor", {
                "schema_name":"portable_file_descriptor","schema_version":CONTRACT_VERSION,"role":role_map.get(base,"DATA"),
                "storage_location":name,"media_type":"text/csv" if name.endswith(".csv") else "application/json" if name.endswith(".json") else "text/markdown" if name.endswith(".md") else "text/plain",
                "file_format":Path(name).suffix.lstrip(".").upper() or "TEXT","byte_size":len(data),"checksum":hashlib.sha256(data).hexdigest(),"row_count":_portable_row_count(name,data),
                "studio_channel_ids":sorted({channel["studio_channel_id"] for manifest in manifests for channel in manifest["included_channels"]}),"dataset_ids":selected,
                "data_access_classification":"PUBLIC","data_origin_classification":"DOCUMENTATION" if name.endswith(".md") else "DERIVED_TECHNICAL_FIELDS" if base == "checksums.sha256" else "COMPETITOR_PUBLIC_DATA",
                "evidence_status":"NOT_APPLICABLE" if name.endswith(".md") or base == "checksums.sha256" else "VERIFIED_EVIDENCE","approval_status":"NOT_REQUIRED","automatic_research_writeback":False,"compression":None,
            })
            descriptors.append(descriptor)
        def first_path(filename: str) -> str | None:
            return next((name for name in sorted(files) if name == filename or name.endswith("/" + filename)), None)
        export_manifest = self.contracts.validate("export_manifest", {
            "schema_name":"export_manifest","schema_version":CONTRACT_VERSION,"export_id":export_id,"export_profile":"MARKET_RESEARCH_DATA_PACK",
            "source_datasets":[{"dataset_id":item["dataset_id"],"dataset_type":item["dataset_type"],"producing_system":"research-system","data_access_classification":"PUBLIC"} for item in manifests],
            "created_at":created,"producing_system":"research-system","files":descriptors,
            "coverage_report_path":first_path("coverage_report.json") or "coverage_report.json","readme_path":"README.md","data_dictionary_path":first_path("data_dictionary.csv"),
            "analysis_guide_path":"AI_ANALYSIS_GUIDE.md","checksums_path":"checksums.sha256","channel_index_path":first_path("channels.csv"),"video_index_path":first_path("videos.csv"),
            "missing_data_report_path":first_path("missing_data.csv"),"split_export":None,"integrity_status":"VERIFIED","no_secrets":True,
            "external_analysis_policy":{"classification":"EXTERNAL_ANALYSIS","observed_source_data":False,"verified_evidence":False,"automatically_approved":False,"automatic_research_writeback":False},
        })
        files["manifest.json"] = json.dumps(export_manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        _assert_export_safe(files)
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(files):
                info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, files[name])
        export_dir = self.root / "exports" / export_id.replace(":", "_")
        target = export_dir / "market_research_data_pack.zip"
        if export_dir.exists():
            raise PublicDataError("PUBLIC_EXPORT_ID_COLLISION", "A conflicting public export already exists.", 409)
        export_dir.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=f".{export_dir.name}.", dir=export_dir.parent))
        try:
            atomic_write_bytes(temporary / target.name, output.getvalue())
            atomic_write_json(temporary / "export_manifest.json", export_manifest)
            os.replace(temporary, export_dir)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        result = {"export_id": export_id, "status":"READY", "dataset_ids":selected,"path":export_id,"zip_sha256":sha256_file(target),"entry_count":len(files),"download_url":f"/api/v2/public-data/exports/{export_id}/download","manifest":export_manifest}
        exports = list(_json(self.exports_path, [])); exports.append(result); atomic_write_json(self.exports_path, exports)
        return result

    def export_bytes(self, export_id: str) -> tuple[bytes, str]:
        record = next((item for item in _json(self.exports_path, []) if item.get("export_id") == export_id), None)
        if record is None:
            raise PublicDataError("PUBLIC_EXPORT_NOT_FOUND", "The public export was not found.", 404)
        path = self.root / "exports" / export_id.replace(":", "_") / "market_research_data_pack.zip"
        if not path.exists():
            raise PublicDataError("PUBLIC_EXPORT_NOT_FOUND", "The public export was not found.", 404)
        return path.read_bytes(), f"research_public_data_{export_id.replace(':', '_')}.zip"

    def list_exports(self) -> list[dict[str, Any]]:
        return list(_json(self.exports_path, []))
