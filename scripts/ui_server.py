from __future__ import annotations

import os
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from research_system.content_development.legacy import ui_server
from research_system.content_development.workspace.legacy_adapter import ensure_workflow_assets


def _has_canonical_channels(root: Path) -> bool:
    return any((root / "channels").glob("*/channel.json"))


def resolve_runtime_root() -> Path:
    configured = os.environ.get("RESEARCH_SYSTEM_RUNTIME_ROOT", "").strip()
    if configured:
        root = Path(configured).expanduser().resolve()
        if not _has_canonical_channels(root):
            raise SystemExit(
                f"RESEARCH_CHANNEL_RUNTIME_BLOCKED: configured runtime has no canonical channels: {root}"
            )
        return root

    current = Path.cwd().resolve()
    if _has_canonical_channels(current):
        return current

    candidates = sorted(
        {
            path.resolve()
            for operating_root in (REPOSITORY_ROOT, REPOSITORY_ROOT.parent)
            for path in (operating_root / "channel_workspaces").glob("*")
            if path.is_dir() and _has_canonical_channels(path)
        }
    )
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        joined = ", ".join(str(path) for path in candidates)
        raise SystemExit(
            "RESEARCH_CHANNEL_RUNTIME_BLOCKED: multiple canonical channel runtimes were found; "
            f"set RESEARCH_SYSTEM_RUNTIME_ROOT to one of: {joined}"
        )
    return current


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if any(value in {"-h", "--help"} for value in args):
        print("usage: python scripts/ui_server.py")
        print(
            "DEPRECATION: scripts/ui_server.py is a compatibility entry point; use python -m research_system.",
            file=sys.stderr,
        )
        return
    if args:
        raise SystemExit(f"unrecognized arguments: {' '.join(args)}")
    root = resolve_runtime_root()
    ensure_workflow_assets(root)
    ui_server.ROOT = root
    ui_server.PROJECTS_DIR = root / "projects"
    ui_server.CHANNEL_DIR = root / "channel" / "mist_of_ages"
    ui_server.CONFIG_DIR = root / ".local"
    ui_server.API_KEY_FILE = root / "youtube_api_key.txt"
    ui_server.OAUTH_CLIENT_FILE = root / "youtube_oauth_client.json"
    ui_server.OAUTH_TOKEN_FILE = root / "youtube_oauth_token.json"
    ui_server.CHANNEL_CONFIG_FILE = ui_server.CONFIG_DIR / "mist_of_ages_channel.json"
    ui_server.MASTER_LEARNINGS_FILE = ui_server.CHANNEL_DIR / "channel_learnings_master.md"
    ui_server.APP_CONTEXT = ui_server.build_app_context(root=root)
    print(
        "DEPRECATION: scripts/ui_server.py is a compatibility entry point; use python -m research_system.",
        file=sys.stderr,
    )
    print(f"Research System runtime root: {root}")
    os.environ.setdefault("PORT", "8766")
    ui_server.main()


if __name__ == "__main__":
    main()
