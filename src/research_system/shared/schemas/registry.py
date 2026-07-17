from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


def _find_repository(start: Path) -> Path:
    for candidate in (start, *start.parents, Path(sys.prefix)):
        if (candidate / "schemas" / "catalog.json").exists():
            return candidate
    raise FileNotFoundError("could not locate schemas/catalog.json")


@dataclass(frozen=True)
class SchemaRecord:
    schema_name: str
    schema_version: str
    relative_path: str
    sha256: str


class SchemaRegistry:
    def __init__(self, repository_root: Path | str):
        self.repository_root = Path(repository_root).resolve()
        self.catalog_path = self.repository_root / "schemas" / "catalog.json"
        self.catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        self.catalog_version = str(self.catalog["catalog_version"])
        self._records = {
            (entry["schema_name"], entry["schema_version"]): SchemaRecord(**entry)
            for entry in self.catalog["schemas"]
        }

    @classmethod
    def from_repository(cls, start: Path | None = None) -> "SchemaRegistry":
        return cls(_find_repository(start or Path(__file__).resolve()))

    def list_schemas(self) -> list[SchemaRecord]:
        return sorted(self._records.values(), key=lambda item: (item.schema_name, item.schema_version))

    def get_record(self, schema_name: str, schema_version: str = "1.0.0") -> SchemaRecord:
        try:
            return self._records[(schema_name, schema_version)]
        except KeyError as exc:
            raise KeyError(f"schema not found: {schema_name}@{schema_version}") from exc

    def load(self, schema_name: str, schema_version: str = "1.0.0") -> dict[str, Any]:
        record = self.get_record(schema_name, schema_version)
        return json.loads((self.repository_root / record.relative_path).read_text(encoding="utf-8"))

    def checksum(self, schema_name: str, schema_version: str = "1.0.0") -> str:
        record = self.get_record(schema_name, schema_version)
        return hashlib.sha256((self.repository_root / record.relative_path).read_bytes()).hexdigest().upper()

    def validate_catalog_integrity(self) -> list[str]:
        errors: list[str] = []
        for record in self.list_schemas():
            path = self.repository_root / record.relative_path
            if not path.exists():
                errors.append(f"missing schema: {record.relative_path}")
                continue
            actual = hashlib.sha256(path.read_bytes()).hexdigest().upper()
            if actual != record.sha256.upper():
                errors.append(f"checksum mismatch: {record.relative_path}")
                continue
            try:
                Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                errors.append(f"invalid schema: {record.relative_path}: {exc}")
        return errors

    def validate(self, schema_name: str, instance: dict[str, Any], schema_version: str = "1.0.0") -> list[str]:
        validator = Draft202012Validator(self.load(schema_name, schema_version), format_checker=FormatChecker())
        return [error.message for error in sorted(validator.iter_errors(instance), key=lambda item: list(item.absolute_path))]

    def readiness(self) -> str:
        return "READY" if len(self._records) == 23 and not self.validate_catalog_integrity() else "NOT_READY"
