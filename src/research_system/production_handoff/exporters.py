from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from ..shared.storage.atomic import atomic_write_json


FINAL_FILENAMES = ("content.md", "publishing_package.md", "production_handoff.json")


def export_three_files(project_dir: Path, target: Path, handoff: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(f"handoff export already exists: {target}")
    staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=target.parent))
    try:
        shutil.copyfile(project_dir / "content.md", staging / "content.md")
        shutil.copyfile(project_dir / "publishing_package.md", staging / "publishing_package.md")
        atomic_write_json(staging / "production_handoff.json", handoff, fsync=True)
        if sorted(path.name for path in staging.iterdir()) != sorted(FINAL_FILENAMES):
            raise ValueError("production export must contain exactly three files")
        os.replace(staging, target)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
