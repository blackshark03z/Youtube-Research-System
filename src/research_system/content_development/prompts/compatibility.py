from __future__ import annotations

from pathlib import Path
from typing import Any

from ..legacy import channel_output_parser, channel_prompt_bundle


def build_legacy_prompt_bundle(
    root: Path | str,
    channel_slug: str,
    project_slug: str,
    step_id: str,
    project: dict[str, Any],
    project_dir: Path,
) -> dict[str, Any]:
    return channel_prompt_bundle.build_prompt_bundle(root, channel_slug, project_slug, step_id, project, project_dir)


def parse_legacy_output(
    root: Path | str,
    channel_slug: str,
    project_slug: str,
    step_id: str,
    bundle_sha256: str,
    output_text: str,
    project: dict[str, Any],
    project_dir: Path,
) -> dict[str, Any]:
    return channel_output_parser.parse_channel_output(
        root, channel_slug, project_slug, step_id, bundle_sha256, output_text, project, project_dir
    )
