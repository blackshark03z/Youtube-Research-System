from __future__ import annotations

import argparse
import json
from pathlib import Path

from .service import export_handoff


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--workspace-root", type=Path, required=True)
    parser.add_argument("--portfolio-id", required=True)
    parser.add_argument("--export-relative-root", required=True)


def execute(args: argparse.Namespace) -> int:
    handoff = export_handoff(
        args.project_dir,
        workspace_root=args.workspace_root,
        portfolio_id=args.portfolio_id,
        export_relative_root=args.export_relative_root,
    )
    print(json.dumps(handoff, indent=2, ensure_ascii=False, sort_keys=True))
    return 0 if handoff["handoff_status"] == "EXPORTED" else 2
