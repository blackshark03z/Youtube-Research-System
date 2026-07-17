from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable, Sequence

from ..serialization.json_codec import deterministic_dumps


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest().upper()


def sha256_file(path: Path | str) -> str:
    return sha256_bytes(Path(path).read_bytes())


def atomic_write_bytes(path: Path | str, data: bytes, *, fsync: bool = False) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            if fsync:
                os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def atomic_write_text(path: Path | str, text: str, *, fsync: bool = False) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), fsync=fsync)


def atomic_write_native_text(path: Path | str, text: str, *, fsync: bool = False) -> None:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    atomic_write_bytes(path, normalized.replace("\n", os.linesep).encode("utf-8"), fsync=fsync)


def atomic_write_json(path: Path | str, value: Any, *, fsync: bool = False) -> None:
    atomic_write_text(path, deterministic_dumps(value), fsync=fsync)


def atomic_write_csv(path: Path | str, fieldnames: Sequence[str], rows: Iterable[dict[str, Any]], *, fsync: bool = False) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_text(path, buffer.getvalue(), fsync=fsync)


def read_json(path: Path | str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def recover_atomic_temps(path: Path | str) -> list[Path]:
    target = Path(path)
    removed: list[Path] = []
    for candidate in target.parent.glob(target.name + ".*.tmp"):
        if candidate.is_file():
            candidate.unlink()
            removed.append(candidate)
    return removed
