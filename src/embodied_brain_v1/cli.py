"""CLI for unitree-embodied-brain-v1 (`embodied-brain` & `unitree-brain-v1`, v2.0.0)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .brain_supervisor import run_offline_scenario
from .planner import plan_and_audit
from .robot_safety import validate_skill_dag
from .sandbox_server import SandboxState, create_sandbox_http_server
from .skills_registry import load_registry_from_dict
from .skills_to_tools import export_tools_json_schema


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="embodied-brain",
        description="Unitree G1/Go2/B2/As2-W/H2-X embodied task planner, hard safety-gate DAG validator & local browser sandbox.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # v2.0.0 runnable commands
    p_plan = sub.add_parser("plan", help="Plan a natural-language task into a Skill DAG and audit against Unitree hard safety gates.")
    p_plan.add_argument("--task", type=str, required=True, help="Natural-language instruction (English or Chinese)")
    p_plan.add_argument("--robot", type=str, default="g1", help="Target robot: g1, go2, b2, as2_w, h2_x (default: g1)")
    p_plan.add_argument("--battery", type=float, default=85.0, help="Current battery percentage in [0, 100] (default: 85)")
    p_plan.add_argument("--backend", choices=["deterministic", "ollama", "openai-compat"], default="deterministic")
    p_plan.add_argument("--endpoint", type=str, default=None, help="Explicit LLM endpoint URL (opt-in ollama/openai-compat only)")
    p_plan.add_argument("--model", type=str, default="qwen2.5:7b", help="Model name for opt-in LLM backend")
    p_plan.add_argument("--api-key-env", type=str, default=None, help="Env var name holding API key for openai-compat backend")
    p_plan.add_argument("--out", type=Path, default=None, help="Optional path to save generated DAG JSON")
    p_plan.add_argument("--strict", action="store_true", help="Exit 1 if any safety gate blocks a DAG node")

    p_val = sub.add_parser("validate", help="Validate an existing Skill DAG JSON file against a Unitree robot's hard safety gates.")
    p_val.add_argument("--dag", type=Path, required=True, help="Path to Skill DAG JSON file")
    p_val.add_argument("--robot", type=str, default=None, help="Target robot override (defaults to DAG's declared robot_id)")
    p_val.add_argument("--battery", type=float, default=85.0, help="Current battery percentage in [0, 100] (default: 85)")
    p_val.add_argument("--strict", action="store_true", help="Exit 1 if any safety gate fails")

    p_srv = sub.add_parser("serve", help="Start the local 127.0.0.1 interactive browser task planner & safety audit console.")
    p_srv.add_argument("--robot", type=str, default="g1", help="Default robot profile (default: g1)")
    p_srv.add_argument("--host", type=str, default="127.0.0.1", help="Strict IPv4 loopback host (default: 127.0.0.1)")
    p_srv.add_argument("--port", type=int, default=8780, help="HTTP port (default: 8780)")

    # v1.0.0 backward-compatible commands
    p_exp = sub.add_parser("export-tools", help="Export skills catalog to deterministic JSON Schema tools.")
    p_exp.add_argument("--skills", type=Path, required=True)

    p_sim = sub.add_parser("simulate", help="Run an offline deterministic command trace through the supervisor.")
    p_sim.add_argument("--skills", type=Path, required=True)
    p_sim.add_argument("--commands", type=Path, required=True)
    p_sim.add_argument("--read-only", action="store_true", help="Enable read-only guard blocking motion skills")
    p_sim.add_argument("--strict", action="store_true", help="Exit 1 if any command step was rejected")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "plan":
            res = plan_and_audit(
                task_text=args.task,
                robot_id=args.robot,
                battery_pct=args.battery,
                backend=args.backend,
                endpoint=args.endpoint,
                model=args.model,
                api_key_env=args.api_key_env,
            )
            if args.out is not None and (not args.strict or res["passed"]):
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(res["dag"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                res["dag_file"] = str(args.out)
            print(json.dumps(res, indent=2, ensure_ascii=True, allow_nan=False))
            return 0 if (not args.strict or res["passed"]) else 1

        if args.cmd == "validate":
            dag_doc = json.loads(args.dag.read_text(encoding="utf-8"))
            target_robot = args.robot or (dag_doc.get("robot_id") if isinstance(dag_doc, dict) else None)
            if not target_robot:
                raise ValueError("Robot profile must be declared in DAG 'robot_id' or supplied via --robot.")
            audit = validate_skill_dag(dag_doc, robot_id=str(target_robot), battery_pct=args.battery)
            print(json.dumps(audit, indent=2, ensure_ascii=True, allow_nan=False))
            return 0 if (not args.strict or audit["passed"]) else 1

        if args.cmd == "serve":
            st = SandboxState(default_robot=args.robot)
            srv, _ = create_sandbox_http_server(st, host=args.host, port=args.port)
            print(f"Unitree Embodied Brain Sandbox listening on http://127.0.0.1:{args.port} (robot={args.robot})", flush=True)
            try:
                srv.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                srv.server_close()
            return 0

        # v1.0.0 legacy paths
        skills_doc = json.loads(args.skills.read_text(encoding="utf-8"))
        reg = load_registry_from_dict(skills_doc)
        if args.cmd == "export-tools":
            out = export_tools_json_schema(reg)
            print(json.dumps(out, indent=2))
            return 0
        cmds = json.loads(args.commands.read_text(encoding="utf-8"))
        rep = run_offline_scenario(reg, cmds, read_only_mode=args.read_only)
        print(json.dumps(rep, indent=2))
        if args.strict and rep["rejected_count"] > 0:
            return 1
        return 0
    except (ValueError, OverflowError, KeyError, RuntimeError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"schema": "guma_brain_v1_cli/2.0.0", "passed": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())
