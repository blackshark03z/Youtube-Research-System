from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}
SKIP_FILES = {"scan_release_secrets.py", "SECRET_SCAN_REPORT_PHASE3.md"}
PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    "openai_key": re.compile(r"sk-[0-9A-Za-z]{20,}"),
    "github_token": re.compile(r"gh[pousr]_[0-9A-Za-z_]{20,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}


def main(argv: list[str] | None = None) -> int:
    roots = [Path(value).resolve() for value in (argv if argv is not None else sys.argv[1:])] or [ROOT]
    findings: list[str] = []
    paths = []
    for root in roots:
        paths.extend([root] if root.is_file() else root.rglob("*"))
    for path in sorted(paths):
        if not path.is_file() or path.name in SKIP_FILES or any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in {".pyc", ".zip", ".png", ".jpg", ".jpeg"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, pattern in PATTERNS.items():
            if pattern.search(text):
                findings.append(f"{path}: {name}")
    if findings:
        print("\n".join(findings))
        return 1
    print("No live-looking secrets detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
