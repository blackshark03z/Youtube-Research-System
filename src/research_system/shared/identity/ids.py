from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime

from ..time.utc import to_utc_iso


_STABLE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def validate_stable_id(value: str) -> str:
    if not isinstance(value, str) or not _STABLE_ID.fullmatch(value):
        raise ValueError("stable ID must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
    return value


def deterministic_id(namespace: str, *components: object, length: int = 20) -> str:
    validate_stable_id(namespace)
    material = "\x1f".join(str(component) for component in components)
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:length]
    return f"{namespace}:{digest}"


def generated_run_id(run_type: str, anchor: datetime, nonce: str | None = None) -> str:
    safe_type = re.sub(r"[^A-Za-z0-9]+", "_", run_type).strip("_").lower() or "run"
    stamp = to_utc_iso(anchor).replace("-", "").replace(":", "").replace("T", "_").replace("Z", "")
    suffix = nonce or uuid.uuid4().hex[:8]
    return validate_stable_id(f"run_{safe_type}_{stamp}_{suffix}")


def generated_project_id(channel_id: str, label: str, anchor: datetime, nonce: str | None = None) -> str:
    validate_stable_id(channel_id)
    safe_label = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_").lower()[:40] or "project"
    date = anchor.strftime("%Y%m%d")
    suffix = nonce or uuid.uuid4().hex[:6]
    return validate_stable_id(f"project_{date}_{safe_label}_{suffix}")

