"""Offline finite-state supervisor with heartbeat staleness watchdog for v1.0 single-robot skeleton."""

from __future__ import annotations

import math
from enum import Enum
from typing import Any, Dict, List, Sequence

from .skill_executor import SkillExecutor
from .skills_registry import SkillRegistry


class SupervisorState(str, Enum):
    BOOT = "BOOT"
    IDLE = "IDLE"
    EXECUTING = "EXECUTING"
    SAFE_HOLD = "SAFE_HOLD"
    ESTOP_LATCHED = "ESTOP_LATCHED"


def _is_finite_non_neg(val: Any) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    try:
        f = float(val)
        return math.isfinite(f) and f >= 0.0
    except (OverflowError, ValueError, TypeError):
        return False


def _require_non_neg_finite(val: Any, name: str) -> float:
    if not _is_finite_non_neg(val):
        raise ValueError(f"{name} must be a finite non-negative number, got {val!r}")
    return float(val)


class BrainSupervisor:
    """Deterministic single-robot state supervisor with watchdog and fail-closed dispatch."""

    def __init__(self, executor: SkillExecutor, heartbeat_timeout_ms: float = 500.0) -> None:
        if not _is_finite_non_neg(heartbeat_timeout_ms) or float(heartbeat_timeout_ms) <= 0.0:
            raise ValueError("heartbeat_timeout_ms must be finite and positive")
        self.executor = executor
        self.heartbeat_timeout_ms = float(heartbeat_timeout_ms)
        self.state = SupervisorState.BOOT
        self.last_heartbeat_ms: float | None = None
        self.audit_log: List[Dict[str, Any]] = []

    def mark_ready(self, now_ms: float) -> SupervisorState:
        ts = _require_non_neg_finite(now_ms, "now_ms")
        self.last_heartbeat_ms = ts
        if not self.executor.estop_latched:
            self.state = SupervisorState.IDLE
        return self.state

    def step(self, command: Dict[str, Any], now_ms: float) -> Dict[str, Any]:
        if not isinstance(command, dict):
            self.state = SupervisorState.SAFE_HOLD
            return {"state": self.state.value, "status": "REJECTED_INVALID_COMMAND", "executed": False, "estop_latched": self.executor.estop_latched}

        skill_name = command.get("skill")
        arguments = command.get("arguments", {})
        spec = self.executor.registry.get(skill_name) if isinstance(skill_name, str) else None

        # Unconditional E-stop MUST latch BEFORE any timestamp or heartbeat validation
        if command.get("estop") is True or (spec is not None and spec.category == "safety_stop"):
            res = self.executor.trigger_estop("supervisor_estop")
            self.state = SupervisorState.ESTOP_LATCHED
            ts_safe = float(now_ms) if _is_finite_non_neg(now_ms) else None
            out = {"state": self.state.value, "now_ms": ts_safe, **res}
            self.audit_log.append(out)
            return out

        try:
            ts = _require_non_neg_finite(now_ms, "now_ms")
        except ValueError as exc:
            self.state = SupervisorState.SAFE_HOLD
            rec = {"state": self.state.value, "status": "SAFE_HOLD_BAD_TIMESTAMP", "executed": False, "estop_latched": self.executor.estop_latched, "error": str(exc)}
            self.audit_log.append(rec)
            return rec

        hb_ms = command.get("heartbeat_ms", ts)
        try:
            hb_val = _require_non_neg_finite(hb_ms, "heartbeat_ms")
        except ValueError as exc:
            self.state = SupervisorState.SAFE_HOLD
            rec = {"state": self.state.value, "status": "SAFE_HOLD_BAD_HEARTBEAT", "executed": False, "estop_latched": self.executor.estop_latched, "error": str(exc)}
            self.audit_log.append(rec)
            return rec

        if ts - hb_val > self.heartbeat_timeout_ms or hb_val > ts + 1000.0:
            self.state = SupervisorState.SAFE_HOLD
            out = {
                "state": self.state.value,
                "status": "SAFE_HOLD_STALE_HEARTBEAT",
                "executed": False,
                "estop_latched": self.executor.estop_latched,
                "age_ms": round(ts - hb_val, 3),
            }
            self.audit_log.append(out)
            return out

        self.last_heartbeat_ms = hb_val
        res = self.executor.execute(skill_name, arguments)
        if res.get("estop_latched"):
            self.state = SupervisorState.ESTOP_LATCHED
        elif res.get("executed"):
            self.state = SupervisorState.EXECUTING
        else:
            self.state = SupervisorState.SAFE_HOLD
        out = {"state": self.state.value, "now_ms": ts, **res}
        self.audit_log.append(out)
        return out


def run_offline_scenario(
    registry: SkillRegistry,
    commands: Sequence[Dict[str, Any]],
    read_only_mode: bool = False,
    heartbeat_timeout_ms: float = 500.0,
) -> Dict[str, Any]:
    if not isinstance(commands, list) or not commands:
        raise ValueError("commands must be a non-empty JSON array")
    executor = SkillExecutor(registry=registry, read_only_mode=read_only_mode)
    sup = BrainSupervisor(executor=executor, heartbeat_timeout_ms=heartbeat_timeout_ms)
    sup.mark_ready(0.0)
    results: List[Dict[str, Any]] = []
    rejected_count = 0
    for idx, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            raise ValueError(f"commands[{idx}] must be a JSON object")
        now_ms = cmd.get("now_ms", float(idx * 100))
        res = sup.step(cmd, now_ms=now_ms)
        if not res.get("executed", False):
            rejected_count += 1
        results.append(res)
    return {
        "schema": "guma_brain_v1_trace/1.0.0",
        "read_only_mode": read_only_mode,
        "final_state": sup.state.value,
        "total_steps": len(results),
        "rejected_count": rejected_count,
        "estop_latched": executor.estop_latched,
        "steps": results,
    }
