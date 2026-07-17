from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parents[1]
PHASE2_SCHEMAS = WORKSPACE / "outputs" / "schemas"
PHASE2_EXAMPLES = WORKSPACE / "outputs" / "examples"
OUTPUT = ROOT / "CHECKSUM_MANIFEST_PHASE3.txt"
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".git", ".venv"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def compare_tree(source_root: Path, destination_root: Path, pattern: str) -> list[str]:
    lines: list[str] = []
    for source in sorted(source_root.rglob(pattern)):
        relative = source.relative_to(source_root)
        destination = destination_root / relative
        source_hash = sha256(source)
        destination_hash = sha256(destination) if destination.exists() else "MISSING"
        status = "MATCH" if source_hash == destination_hash else "MISMATCH"
        lines.append(f"COPY {status} {source_hash} {destination_hash} {relative.as_posix()}")
    return lines


def main() -> int:
    lines = [
        "PHASE 3 CHECKSUM MANIFEST",
        "ALGORITHM SHA256",
        "",
        "PHASE2_SCHEMA_COPY",
        *compare_tree(PHASE2_SCHEMAS, ROOT / "schemas" / "1.0.0", "*.schema.json"),
        "",
        "PHASE2_EXAMPLE_COPY",
        *compare_tree(PHASE2_EXAMPLES, ROOT / "examples", "*.json"),
        "",
        "REPOSITORY_FILES",
    ]
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == OUTPUT or any(part in SKIP_PARTS for part in path.parts):
            continue
        lines.append(f"FILE {sha256(path)} {path.relative_to(ROOT).as_posix()}")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    mismatches = [line for line in lines if line.startswith("COPY MISMATCH")]
    print(f"wrote {OUTPUT.name}; mismatches={len(mismatches)}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())

