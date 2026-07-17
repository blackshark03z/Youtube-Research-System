from __future__ import annotations

import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from research_system.content_development.legacy import ui_server
from research_system.content_development.workspace.legacy_adapter import ensure_workflow_assets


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
    root = Path.cwd().resolve()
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
    print(
        "DEPRECATION: scripts/ui_server.py is a compatibility entry point; use python -m research_system.",
        file=sys.stderr,
    )
    ui_server.main()


if __name__ == "__main__":
    main()
