from __future__ import annotations

import argparse
import json
from pathlib import Path

from research_system.shared.schemas.registry import SchemaRegistry


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate canonical JSON and portable paths in acceptance outputs.")
    parser.add_argument("roots", nargs="+", type=Path)
    args = parser.parse_args()
    registry = SchemaRegistry.from_repository()
    validated = 0
    for root in args.roots:
        root = root.resolve()
        for path in root.rglob("*.json"):
            payload = json.loads(path.read_text(encoding="utf-8"))
            records = payload if isinstance(payload, list) else [payload]
            for record in records:
                if not isinstance(record, dict) or not record.get("schema_name"):
                    continue
                errors = registry.validate(record["schema_name"], record, str(record.get("schema_version", "1.0.0")))
                if errors:
                    raise SystemExit(f"{path}: {'; '.join(errors)}")
                validated += 1
            text = path.read_text(encoding="utf-8")
            if str(root) in text or "C:\\Users\\" in text:
                raise SystemExit(f"absolute local path in portable output: {path}")
    print(json.dumps({"status": "VALID", "schema_records": validated, "portable_paths": "PASS"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
