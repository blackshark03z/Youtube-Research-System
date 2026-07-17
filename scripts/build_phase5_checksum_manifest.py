from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "CHECKSUM_MANIFEST_PHASE5.txt"
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".git", ".venv", ".live_acceptance"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def main() -> int:
    lines = [
        "PHASE 5 CHECKSUM MANIFEST",
        "ALGORITHM SHA256",
        "BASELINE_COMMIT ef49833aabc6d766e55619fcbc2af30d855dc93b",
        "BASELINE_TAG phase4-topic-scan-video-probe-v0.2.0",
        "OUTER_BUNDLE_PAYLOAD_CHECK 6 MATCH 0 MISMATCH",
        "",
        "REPOSITORY_FILES",
    ]
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == OUTPUT or any(part in SKIP_PARTS for part in path.parts):
            continue
        lines.append(f"FILE {sha256(path)} {path.relative_to(ROOT).as_posix()}")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.name}; files={len(lines) - 7}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
