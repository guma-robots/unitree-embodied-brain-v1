"""CLI for unitree-embodied-brain-v1 (offline JSON Schema export & trace simulation)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .brain_supervisor import run_offline_scenario
from .skills_registry import load_registry_from_dict
from .skills_to_tools import export_tools_json_schema


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline v1.0 skill-registry tool exporter and fail-closed supervisor simulator.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export-tools", help="Export skills catalog to deterministic JSON Schema tools.")
    p_exp.add_argument("--skills", type=Path, required=True)

    p_sim = sub.add_parser("simulate", help="Run an offline deterministic command trace through the supervisor.")
    p_sim.add_argument("--skills", type=Path, required=True)
    p_sim.add_argument("--commands", type=Path, required=True)
    p_sim.add_argument("--read-only", action="store_true", help="Enable read-only guard blocking motion skills")
    p_sim.add_argument("--strict", action="store_true", help="Exit 1 if any command step was rejected")

    args = parser.parse_args(argv)
    try:
        skills_doc = json.loads(args.skills.read_text(encoding="utf-8"))
        reg = load_registry_from_dict(skills_doc)
        if args.cmd == "export-tools":
            out = export_tools_json_schema(reg)
            print(json.dumps(out, indent=2))
            return 0
        cmds = json.loads(args.commands.read_text(encoding="utf-8"))
        rep = run_offline_scenario(reg, cmds, read_only_mode=args.read_only)
    except (ValueError, OverflowError, KeyError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"schema": "guma_brain_v1_cli/1.0.0", "passed": False, "error": str(exc)}, indent=2))
        return 1

    print(json.dumps(rep, indent=2))
    if args.strict and rep["rejected_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
