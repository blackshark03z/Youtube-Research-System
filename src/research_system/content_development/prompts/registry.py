from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ..workspace.legacy_adapter import ASSET_ROOT, ensure_workflow_assets


class PromptRegistry:
    def __init__(self, workspace_root: Path | str):
        self.root = Path(workspace_root).resolve()
        ensure_workflow_assets(self.root)

    def workflow_registry(self) -> dict[str, Any]:
        return json.loads((self.root / "workflows" / "registry.json").read_text(encoding="utf-8"))

    def prompt_manifest(self, workflow_id: str, version: str) -> dict[str, Any]:
        path = self.root / "workflows" / workflow_id / f"v{version}" / "prompts" / "manifest.json"
        if not path.exists():
            raise FileNotFoundError(f"prompt manifest not found: {workflow_id}@{version}")
        return json.loads(path.read_text(encoding="utf-8"))

    def describe_bundle(self, workflow_id: str, version: str) -> dict[str, Any]:
        registry = self.workflow_registry()
        version_entry = registry["workflows"][workflow_id]["versions"][version]
        definition = self.root / "workflows" / version_entry["definition_path"]
        actual = hashlib.sha256(definition.read_bytes()).hexdigest().upper()
        if actual != version_entry["definition_sha256"]:
            raise ValueError("workflow definition checksum mismatch")
        return {
            "prompt_bundle_id": workflow_id,
            "prompt_version": version,
            "source_location": definition.relative_to(self.root).as_posix(),
            "checksum": actual,
            "channel_applicability": sorted(
                slug for slug, item in registry.get("channel_defaults", {}).items()
                if item.get("workflow_id") == workflow_id
            ),
            "workflow_version": version,
        }
