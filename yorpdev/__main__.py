"""Read-only command line interface."""
import argparse
import json
import sys
from pathlib import Path

from .core import ValidationError, evaluate, load_json

def main() -> int:
    parser = argparse.ArgumentParser(description="YorpDev foundation (execution locked)")
    parser.add_argument("command", choices=("validate", "next", "status"))
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Configuration directory")
    args = parser.parse_args()
    try:
        result = evaluate(load_json(args.root / "policy.json"), load_json(args.root / "queue.json"))
    except ValidationError as exc:
        print(f"Validation failed: {exc}", file=sys.stderr)
        return 2
    if args.command == "validate":
        result = {"valid": True, "execution_enabled": False}
    elif args.command == "next":
        result = {"execution_enabled": False, "proposed_task": result["next_task"]}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
