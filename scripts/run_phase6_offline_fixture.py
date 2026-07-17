from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from research_system.offline_flow import run_offline_flow


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the synthetic Phase 6 offline acceptance flow.")
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--verdict", choices=("PRODUCE", "HOLD", "REJECT"), default="PRODUCE")
    args = parser.parse_args()
    result = run_offline_flow(args.output_root, operator_verdict=args.verdict)
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
