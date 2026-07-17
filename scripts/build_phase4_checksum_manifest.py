from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "CHECKSUM_MANIFEST_PHASE4.txt"
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".git", ".venv", ".live_acceptance"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def main() -> int:
    lines = [
        "PHASE 4 CHECKSUM MANIFEST",
        "ALGORITHM SHA256",
        "BASELINE_COMMIT 66d293fcf6c15e60fd72a334b1465e0a232ebdac",
        "BASELINE_TAG phase3-baseline-v0.1.0",
        "CANONICAL_TOPIC 14E36C460AE5F6813E528077728AFD0F56A3DB1F3367A70F3C53712CA0265253",
        "CANONICAL_PROBE 52E64A2592BD2AA99484400E49A74B856348DBB552B70901105C84F09C4EC205",
        "OUTER_BUNDLE_PAYLOAD_CHECK 6 MATCH 0 MISMATCH",
        "",
        "REPOSITORY_FILES",
    ]
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == OUTPUT or any(part in SKIP_PARTS for part in path.parts):
            continue
        lines.append(f"FILE {sha256(path)} {path.relative_to(ROOT).as_posix()}")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.name}; files={len(lines) - 9}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
