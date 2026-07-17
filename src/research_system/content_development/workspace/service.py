from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.storage.atomic import atomic_write_text
from ..legacy import channel_workspace
from .legacy_adapter import authorize_channel_workflow, ensure_workflow_assets


PENDING_METRICS = "metric,status\nreach,PENDING\n"


def create_channel(
    root: Path | str,
    *,
    channel_slug: str,
    display_name: str,
    youtube_channel_id: str,
    youtube_handle: str = "",
    analytics_window_days: int = 90,
) -> dict[str, Any]:
    ensure_workflow_assets(root)
    channel = channel_workspace.create_channel_workspace(
        root,
        channel_slug,
        display_name,
        youtube_channel_id,
        youtube_handle,
        analytics_window_days,
    )
    paths = channel_workspace.canonical_channel_paths(root, channel_slug)
    if not paths.channel_metrics_csv.exists():
        atomic_write_text(paths.channel_metrics_csv, PENDING_METRICS, fsync=True)
    authorize_channel_workflow(root, channel_slug)
    return channel


def open_channel(root: Path | str, channel_slug: str) -> dict[str, Any]:
    ensure_workflow_assets(root)
    return channel_workspace.load_channel(root, channel_slug)
