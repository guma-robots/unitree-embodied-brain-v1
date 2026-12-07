"""Fail-closed offline skill executor with unconditional E-stop latching and read-only guard."""

from __future__ import annotations

from typing import Any, Dict, List

from .skills_registry import SkillRegistry


class SkillExecutor:
    """Offline deterministic executor enforcing safety gates without live hardware drivers."""

    def __init__(self, registry: SkillRegistry, read_only_mode: bool = False) -> None:
        if not isinstance(read_only_mode, bool):
            raise ValueError("read_only_mode must be a strict boolean")
        self.registry = registry
        self.read_only_mode = read_only_mode
        self.estop_latched = False
        self.history: List[Dict[str, Any]] = []

    def trigger_estop(self, reason: str = "operator_estop") -> Dict[str, Any]:
        """Reverse/stop action is NEVER gated: always latches immediately."""
        self.estop_latched = True
        rec = {
            "status": "ESTOP_LATCHED",
            "executed": True,
            "estop_latched": True,
            "reason": str(reason),
        }
        self.history.append(rec)
        return rec

    def clear_estop(self, operator_confirmed: bool, fault_cleared: bool) -> bool:
        """Requires strict boolean confirmation on both operator_confirmed and fault_cleared."""
        if operator_confirmed is True and fault_cleared is True:
            self.estop_latched = False
            return True
        return False

    def execute(self, skill_name: Any, arguments: Any) -> Dict[str, Any]:
        spec = self.registry.get(skill_name)
        # Unconditional safety-stop skills are NEVER blocked by E-stop latch or read-only mode
        if spec is not None and spec.category == "safety_stop":
            val_errs = self.registry.validate_call(skill_name, arguments)
            if val_errs:
                self.estop_latched = True
                rec = {"skill": skill_name, "status": "ESTOP_LATCHED", "executed": True, "estop_latched": True, "errors": val_errs}
                self.history.append(rec)
                return rec
            self.estop_latched = True
            rec = {"skill": skill_name, "status": "ESTOP_LATCHED", "executed": True, "estop_latched": True, "arguments": dict(arguments)}
            self.history.append(rec)
            return rec

        val_errs = self.registry.validate_call(skill_name, arguments)
        if val_errs:
            rec = {"skill": skill_name, "status": "REJECTED_INVALID_ARGS", "executed": False, "estop_latched": self.estop_latched, "errors": val_errs}
            self.history.append(rec)
            return rec

        assert spec is not None
        if self.estop_latched and spec.category == "motion":
            rec = {"skill": skill_name, "status": "BLOCKED_ESTOP_LATCHED", "executed": False, "estop_latched": True, "errors": ["E-stop is latched; motion blocked"]}
            self.history.append(rec)
            return rec

        if self.read_only_mode and spec.category == "motion":
            rec = {"skill": skill_name, "status": "BLOCKED_READ_ONLY", "executed": False, "estop_latched": self.estop_latched, "errors": ["read_only_mode blocks motion skills"]}
            self.history.append(rec)
            return rec

        rec = {
            "skill": skill_name,
            "category": spec.category,
            "status": "SIMULATED_OK",
            "executed": True,
            "estop_latched": self.estop_latched,
            "arguments": dict(arguments),
        }
        self.history.append(rec)
        return rec
