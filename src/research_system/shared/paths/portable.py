from __future__ import annotations

import re
from pathlib import Path, PurePosixPath


def normalize_relative_path(value: str) -> str:
    if re.match(r"^[A-Za-z]:[\\/]", value) or value.startswith(("/", "\\")):
        raise ValueError("absolute paths are not portable")
    parts = value.replace("\\", "/").split("/")
    if any(part == ".." for part in parts):
        raise ValueError("parent traversal is not portable")
    normalized = PurePosixPath(*[part for part in parts if part not in ("", ".")]).as_posix()
    if not normalized or normalized == ".":
        raise ValueError("portable path cannot be empty")
    return normalized


def resolve_within(root: Path | str, relative: str) -> Path:
    root_path = Path(root).resolve()
    target = (root_path / normalize_relative_path(relative)).resolve()
    if target != root_path and root_path not in target.parents:
        raise ValueError("resolved path escapes root")
    return target

