from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas" / "1.0.0"
CATALOG_PATH = ROOT / "schemas" / "catalog.json"


def main() -> int:
    entries = []
    for path in sorted(SCHEMA_DIR.glob("*.schema.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries.append(
            {
                "schema_name": payload["title"],
                "schema_version": "1.0.0",
                "relative_path": path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest().upper(),
            }
        )
    if len(entries) != 23:
        raise SystemExit(f"expected 23 schemas, found {len(entries)}")
    catalog = {
        "catalog_version": "1.0.0",
        "schema_draft": "https://json-schema.org/draft/2020-12/schema",
        "provenance": "Phase 2 outputs/schemas copied byte-identically on 2026-07-17",
        "immutable_release": True,
        "schemas": entries,
    }
    CATALOG_PATH.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {CATALOG_PATH} with {len(entries)} schemas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

