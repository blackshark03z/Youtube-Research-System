from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from ..shared.secrets.safety import validate_no_secret_fields


CONTRACT_VERSION = "0.1.0-draft"
CONTRACT_NAMES = (
    "shared_channel_reference",
    "data_connection_reference",
    "collection_job_record",
    "dataset_manifest",
    "coverage_report",
    "portable_file_descriptor",
    "export_manifest",
)


def contract_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "contracts" / "milestone1" / CONTRACT_VERSION
        if (candidate / "MANIFEST.json").exists():
            return candidate
    raise FileNotFoundError("Milestone 1 contract copy was not found")


def _validate_portable_path(value: str) -> None:
    path = value.replace("\\", "/")
    if not path or path.startswith("/") or ":" in path.split("/", 1)[0] or ".." in path.split("/"):
        raise ValueError("storage location must be a portable relative path")


class SharedContractRegistry:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root).resolve() if root else contract_root()
        manifest = json.loads((self.root / "MANIFEST.json").read_text(encoding="utf-8"))
        if manifest.get("contract_version") != CONTRACT_VERSION:
            raise ValueError("Milestone 1 contract version is not supported")
        for name, expected in manifest.get("files", {}).items():
            actual = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
            if actual != expected:
                raise ValueError(f"Milestone 1 contract checksum mismatch: {name}")
        self.schemas = {
            name: json.loads((self.root / f"{name}.schema.json").read_text(encoding="utf-8"))
            for name in CONTRACT_NAMES
        }
        self.registry = Registry().with_resources([
            (schema["$id"], Resource.from_contents(schema))
            for schema in self.schemas.values()
        ])

    def validate(self, name: str, value: dict[str, Any]) -> dict[str, Any]:
        validate_no_secret_fields(value)
        validator = Draft202012Validator(
            self.schemas[name], registry=self.registry, format_checker=FormatChecker()
        )
        errors = sorted(validator.iter_errors(value), key=lambda item: list(item.path))
        if errors:
            raise ValueError("; ".join(error.message for error in errors))
        if name == "portable_file_descriptor":
            _validate_portable_path(value["storage_location"])
        if name == "export_manifest":
            paths = [item["storage_location"] for item in value["files"]]
            if len(paths) != len(set(paths)):
                raise ValueError("export paths must be unique")
            for path in paths:
                _validate_portable_path(path)
        return value
