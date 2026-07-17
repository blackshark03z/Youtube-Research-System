from __future__ import annotations

from pathlib import Path

from ...shared.storage.atomic import atomic_write_text


def preserve_competitor_reference(project_dir: Path | str, markdown: str) -> Path:
    target = Path(project_dir) / "input" / "competitor_reference.md"
    if target.exists() and target.read_text(encoding="utf-8") != markdown:
        raise ValueError("competitor reference already exists with different content")
    if not target.exists():
        atomic_write_text(target, markdown, fsync=True)
    return target
