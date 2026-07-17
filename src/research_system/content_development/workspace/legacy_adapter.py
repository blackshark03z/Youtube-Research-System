from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from ...shared.storage.atomic import atomic_write_text


ASSET_ROOT = Path(__file__).resolve().parents[1] / "prompts" / "assets" / "workflows"


def _checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def ensure_workflow_assets(workspace_root: Path | str) -> list[str]:
    root = Path(workspace_root).resolve()
    installed: list[str] = []
    for source in sorted(ASSET_ROOT.rglob("*")):
        if not source.is_file():
            continue
        relative = source.relative_to(ASSET_ROOT)
        target = root / "workflows" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if relative.as_posix() == "registry.json":
                existing = json.loads(target.read_text(encoding="utf-8"))
                canonical = json.loads(source.read_text(encoding="utf-8"))
                if existing.get("workflows") != canonical.get("workflows"):
                    raise ValueError(f"existing workflow registry definitions differ: {target}")
                continue
            if _checksum(target) != _checksum(source):
                raise ValueError(f"existing workflow asset differs: {target}")
            continue
        shutil.copyfile(source, target)
        installed.append(target.relative_to(root).as_posix())
    return installed


def authorize_channel_workflow(workspace_root: Path | str, channel_slug: str) -> None:
    registry_path = Path(workspace_root).resolve() / "workflows" / "registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    if not registry["workflows"]:
        raise ValueError("workflow registry is empty")
    workflow_id = sorted(registry["workflows"])[0]
    registry.setdefault("channel_defaults", {})[channel_slug] = {"workflow_id": workflow_id}
    payload = json.dumps(registry, indent=2, ensure_ascii=False) + "\n"
    atomic_write_text(registry_path, payload, fsync=True)


def latest_channel_binding(workspace_root: Path | str, channel_slug: str) -> tuple[str, str]:
    registry_path = Path(workspace_root).resolve() / "workflows" / "registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    workflow_id = registry["channel_defaults"][channel_slug]["workflow_id"]
    versions = registry["workflows"][workflow_id]["versions"]
    active = [version for version, item in versions.items() if item["status"] == "ACTIVE"]
    if not active:
        raise ValueError("channel has no active workflow version")
    return workflow_id, sorted(active, key=lambda value: tuple(int(part) for part in value.split(".")))[-1]
