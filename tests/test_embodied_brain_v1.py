import contextlib
import copy
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from embodied_brain_v1.brain_supervisor import BrainSupervisor, SupervisorState, run_offline_scenario
from embodied_brain_v1.cli import main as cli_main
from embodied_brain_v1.skill_executor import SkillExecutor
from embodied_brain_v1.skills_registry import SkillParam, SkillRegistry, SkillSpec, load_registry_from_dict
from embodied_brain_v1.skills_to_tools import export_tools_json_schema

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SKILLS_PATH = EXAMPLES / "sample_skills_v1.json"
TRACE_PATH = EXAMPLES / "sample_command_trace_v1.json"


class TestEmbodiedBrainV1(unittest.TestCase):
    def setUp(self):
        self.skills_doc = json.loads(SKILLS_PATH.read_text(encoding="utf-8"))
        self.reg = load_registry_from_dict(self.skills_doc)

    def test_01_loads_sample_registry_and_exports_json_schema(self):
        schema = export_tools_json_schema(self.reg)
        self.assertEqual(schema["tool_count"], 4)
        names = [t["function"]["name"] for t in schema["tools"]]
        self.assertEqual(names, sorted(names))

    def test_02_rejects_duplicate_skill_registration(self):
        with self.assertRaises(ValueError):
            self.reg.register(SkillSpec(name="wave_greeting", description="dup", category="motion"))

    def test_03_rejects_duplicate_param_name(self):
        bad = SkillSpec(
            name="bad_skill",
            description="dup param",
            category="read_only",
            params=(
                SkillParam("x", "number", "first"),
                SkillParam("x", "number", "second"),
            ),
        )
        with self.assertRaises(ValueError):
            self.reg.register(bad)

    def test_04_rejects_non_finite_and_bool_numeric_args(self):
        for bad_val in (math.nan, math.inf, -math.inf, True, "0.8"):
            errs = self.reg.validate_call("wave_greeting", {"hand": "left", "speed_scale": bad_val})
            self.assertTrue(errs, f"Expected error for {bad_val!r}")

    def test_05_rejects_unhashable_list_skill_name_gracefully(self):
        errs = self.reg.validate_call(["wave_greeting"], {})
        self.assertTrue(errs)
        self.assertIn("Unknown or invalid skill", errs[0])

    def test_06_rejects_unknown_extra_argument_fail_closed(self):
        errs = self.reg.validate_call("query_battery_status", {"unexpected": 1})
        self.assertTrue(any("Unexpected argument" in e for e in errs))

    def test_07_read_only_mode_blocks_motion_but_allows_query_and_estop(self):
        ex = SkillExecutor(self.reg, read_only_mode=True)
        r_q = ex.execute("query_battery_status", {})
        self.assertTrue(r_q["executed"])
        r_m = ex.execute("wave_greeting", {"hand": "left", "speed_scale": 0.8})
        self.assertFalse(r_m["executed"])
        self.assertEqual(r_m["status"], "BLOCKED_READ_ONLY")
        r_s = ex.execute("emergency_stop", {"reason": "test_stop"})
        self.assertTrue(r_s["executed"])
        self.assertTrue(ex.estop_latched)

    def test_08_estop_latches_unconditionally_and_requires_dual_clear(self):
        ex = SkillExecutor(self.reg, read_only_mode=False)
        ex.trigger_estop("fault")
        r_m = ex.execute("step_forward_m", {"distance_m": 0.5})
        self.assertFalse(r_m["executed"])
        self.assertEqual(r_m["status"], "BLOCKED_ESTOP_LATCHED")
        self.assertFalse(ex.clear_estop(operator_confirmed=True, fault_cleared=False))
        self.assertFalse(ex.clear_estop(operator_confirmed="true", fault_cleared=True))  # type: ignore[arg-type]
        self.assertTrue(ex.clear_estop(operator_confirmed=True, fault_cleared=True))
        self.assertTrue(ex.execute("step_forward_m", {"distance_m": 0.5})["executed"])

    def test_09_supervisor_stale_heartbeat_triggers_safe_hold(self):
        ex = SkillExecutor(self.reg)
        sup = BrainSupervisor(ex, heartbeat_timeout_ms=200.0)
        sup.mark_ready(1000.0)
        res = sup.step({"heartbeat_ms": 500.0, "skill": "step_forward_m", "arguments": {"distance_m": 0.5}}, now_ms=1100.0)
        self.assertFalse(res["executed"])
        self.assertEqual(sup.state, SupervisorState.SAFE_HOLD)

    def test_10_supervisor_estop_bypasses_stale_heartbeat(self):
        ex = SkillExecutor(self.reg)
        sup = BrainSupervisor(ex, heartbeat_timeout_ms=100.0)
        sup.mark_ready(1000.0)
        res = sup.step({"heartbeat_ms": 0.0, "skill": "emergency_stop", "arguments": {"reason": "urgent"}}, now_ms=5000.0)
        self.assertTrue(res["executed"])
        self.assertEqual(sup.state, SupervisorState.ESTOP_LATCHED)

    def test_11_supervisor_rejects_nan_heartbeat_gracefully(self):
        ex = SkillExecutor(self.reg)
        sup = BrainSupervisor(ex)
        res = sup.step({"heartbeat_ms": math.nan, "skill": "query_battery_status", "arguments": {}}, now_ms=100.0)
        self.assertFalse(res["executed"])
        self.assertEqual(res["status"], "SAFE_HOLD_BAD_HEARTBEAT")

    def test_12_run_offline_scenario_sample_trace_passes(self):
        cmds = json.loads(TRACE_PATH.read_text(encoding="utf-8"))
        rep = run_offline_scenario(self.reg, cmds, read_only_mode=False)
        self.assertEqual(rep["total_steps"], 3)
        self.assertEqual(rep["rejected_count"], 0)
        self.assertTrue(rep["estop_latched"])

    def test_13_enum_mismatch_and_out_of_range_rejected(self):
        self.assertTrue(self.reg.validate_call("wave_greeting", {"hand": "middle", "speed_scale": 0.8}))
        self.assertTrue(self.reg.validate_call("wave_greeting", {"hand": "left", "speed_scale": 1.5}))

    def test_14_cli_export_tools_and_simulate_strict_pass(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc1 = cli_main(["export-tools", "--skills", str(SKILLS_PATH)])
        self.assertEqual(rc1, 0)
        self.assertEqual(json.loads(buf.getvalue())["tool_count"], 4)

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = cli_main(["simulate", "--skills", str(SKILLS_PATH), "--commands", str(TRACE_PATH), "--strict"])
        self.assertEqual(rc2, 0)
        self.assertEqual(json.loads(buf2.getvalue())["rejected_count"], 0)

    def test_15_cli_simulate_read_only_strict_exits_1(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["simulate", "--skills", str(SKILLS_PATH), "--commands", str(TRACE_PATH), "--read-only", "--strict"])
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(buf.getvalue())["rejected_count"], 1)

    def test_16_cli_malformed_skills_returns_structured_json_exit_1(self):
        with tempfile.TemporaryDirectory() as td:
            bad_p = Path(td) / "bad.json"
            bad_p.write_text('{"schema": "wrong/0.0", "skills": []}', encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["export-tools", "--skills", str(bad_p)])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["passed"])
            self.assertIn("Unsupported skills schema", payload["error"])

    def test_17_rejects_non_dict_root_and_empty_commands(self):
        with self.assertRaises(ValueError):
            load_registry_from_dict(["not", "a", "dict"])
        with self.assertRaises(ValueError):
            run_offline_scenario(self.reg, [])

    def test_18_rejects_bool_as_heartbeat_timeout_and_read_only(self):
        with self.assertRaises(ValueError):
            SkillExecutor(self.reg, read_only_mode="true")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            BrainSupervisor(SkillExecutor(self.reg), heartbeat_timeout_ms=True)  # type: ignore[arg-type]

    def test_19_estop_latches_unconditionally_even_with_nan_inf_time_or_heartbeat(self):
        for bad_ts, bad_hb in ((math.nan, 0.0), (math.inf, math.nan), (100.0, math.inf)):
            ex = SkillExecutor(self.reg)
            sup = BrainSupervisor(ex)
            res = sup.step({"estop": True, "heartbeat_ms": bad_hb}, now_ms=bad_ts)
            self.assertTrue(res["executed"])
            self.assertTrue(res["estop_latched"])
            self.assertTrue(ex.estop_latched)
            self.assertEqual(sup.state, SupervisorState.ESTOP_LATCHED)

    def test_20_huge_json_integer_overflow_handled_cleanly_without_crash(self):
        huge = 10 ** 400
        errs = self.reg.validate_call("wave_greeting", {"hand": "left", "speed_scale": huge})
        self.assertTrue(errs)
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "huge_cmd.json"
            fp.write_text(json.dumps([{"now_ms": 100, "heartbeat_ms": 95, "skill": "wave_greeting", "arguments": {"hand": "left", "speed_scale": huge}}]), encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["simulate", "--skills", str(SKILLS_PATH), "--commands", str(fp), "--strict"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["rejected_count"], 1)

    def test_21_non_finite_now_ms_on_non_estop_command_holds_safely(self):
        ex = SkillExecutor(self.reg)
        sup = BrainSupervisor(ex)
        res = sup.step({"heartbeat_ms": 100.0, "skill": "query_battery_status", "arguments": {}}, now_ms=math.nan)
        self.assertFalse(res["executed"])
        self.assertEqual(res["status"], "SAFE_HOLD_BAD_TIMESTAMP")


if __name__ == "__main__":
    unittest.main()
