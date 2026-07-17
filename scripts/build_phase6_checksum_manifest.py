from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "CHECKSUM_MANIFEST_PHASE6.txt"
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".git", ".venv", ".live_acceptance"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def main() -> int:
    lines = [
        "PHASE 6 CHECKSUM MANIFEST",
        "ALGORITHM SHA256",
        "BASELINE_COMMIT 88c6ca5b775e603b0b67f75ae82fd56df911d0c5",
        "BASELINE_TAG phase5-market-competitor-v0.3.0",
        "OUTER_BUNDLE_SHA256 E0D8378D9BE9CBA4F1EC9416F2DA9BB38C28AD046FD13173AD05A17E87FF9739",
        "COLLECTOR_ZIP_SHA256 BF805F38E801AD250B89E0842883FD15B3A72CF47F9B247BE216F993D2D8BE5D",
        "",
        "REPOSITORY_FILES",
    ]
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == OUTPUT or any(part in SKIP_PARTS for part in path.parts):
            continue
        lines.append(f"FILE {sha256(path)} {path.relative_to(ROOT).as_posix()}")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.name}; files={len(lines) - 8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
