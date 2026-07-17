from __future__ import annotations

from pathlib import Path

from ..legacy.channel_workspace import canonical_channel_paths, ensure_descendant, validate_channel_slug


def project_directory(root: Path | str, channel_slug: str, project_slug: str) -> Path:
    if not project_slug or any(part in {"", ".", ".."} for part in Path(project_slug).parts):
        raise ValueError("invalid project slug")
    channel = canonical_channel_paths(root, validate_channel_slug(channel_slug))
    return ensure_descendant(channel.projects_dir / project_slug, channel.projects_dir)


def portable_project_location(channel_slug: str, project_slug: str) -> str:
    return f"channels/{validate_channel_slug(channel_slug)}/projects/{project_slug}"
