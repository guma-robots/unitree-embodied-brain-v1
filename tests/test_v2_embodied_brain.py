"""v2.0.0 tests: Per-robot hard safety gates, DAG cycles, keepout zones, H2-X blocks, RTH, planner & HTTP sandbox."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from embodied_brain_v1 import __version__
from embodied_brain_v1.cli import main as cli_main
from embodied_brain_v1.planner import plan_and_audit
from embodied_brain_v1.robot_safety import validate_skill_dag
from embodied_brain_v1.sandbox_server import SandboxState, create_sandbox_http_server


class TestRobotSafetyAndPlannerV2(unittest.TestCase):
    def test_version_is_2_0_0(self) -> None:
        self.assertEqual(__version__, "2.0.0")

    def test_g1_patrol_and_wave_passes(self) -> None:
        res = plan_and_audit(
            "Patrol zone A at 0.8 m/s, inspect target, wave greeting, then return to dock",
            robot_id="g1",
            battery_pct=85.0,
        )
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["audit"]["blocked_count"], 0)
        self.assertGreaterEqual(res["audit"]["allowed_count"], 4)
        # Verify navigate_to actually targeted Zone A (2.0, 1.0) rather than Dock (0.0, 0.0)!
        nav_nodes = [n for n in res["dag"]["nodes"] if n["skill"] == "navigate_to"]
        self.assertEqual(len(nav_nodes), 1)
        self.assertEqual((nav_nodes[0]["arguments"]["target_x"], nav_nodes[0]["arguments"]["target_y"]), (2.0, 1.0))

    def test_return_to_dock_override_and_post_estop_motion_blocked(self) -> None:
        # Caller-selected non-dock coordinates on return_to_dock must be rejected under low battery!
        spoof_rth = {
            "nodes": [
                {"id": "n1", "skill": "return_to_dock", "depends_on": [], "arguments": {"target_x": 3.0, "target_y": 3.0, "speed_mps": 0.5}},
            ]
        }
        a1 = validate_skill_dag(spoof_rth, robot_id="g1", battery_pct=10.0)
        self.assertFalse(a1["passed"])
        self.assertTrue(any("override" in r.lower() for r in a1["node_results"][0]["reasons"]))

        # Motion scheduled after an in-DAG E-stop must be blocked!
        post_estop = {
            "nodes": [
                {"id": "e1", "skill": "emergency_stop", "depends_on": [], "arguments": {}},
                {"id": "m1", "skill": "navigate_to", "depends_on": ["e1"], "arguments": {"target_x": 1.0, "target_y": 0.0, "speed_mps": 0.5}},
            ]
        }
        a2 = validate_skill_dag(post_estop, robot_id="g1", battery_pct=90.0)
        self.assertFalse(a2["passed"])
        self.assertFalse(a2["node_results"][1]["passed"])

        # Ollama backend refuses non-loopback endpoints
        with self.assertRaises(ValueError):
            plan_and_audit("inspect", robot_id="g1", backend="ollama", endpoint="http://198.51.100.10:11434/api/chat")

    def test_h2x_hard_blocks_backflip_and_dance(self) -> None:
        res = plan_and_audit("Perform a backflip dance at 1.5 m/s", robot_id="h2_x", battery_pct=90.0)
        self.assertFalse(res["passed"])
        skills_blocked = {n["skill"] for n in res["audit"]["node_results"] if not n["passed"]}
        self.assertIn("backflip_stunt", skills_blocked)
        self.assertIn("dance_performance", skills_blocked)

    def test_payload_speed_keepout_and_low_battery_rth_gates(self) -> None:
        # G1 2kg cap rejects 10kg payload; B2 40kg cap allows 35kg
        g1_heavy = plan_and_audit("Carry 10 kg box to (2.0, 1.0) at 0.8 m/s", robot_id="g1", battery_pct=80.0)
        self.assertFalse(g1_heavy["passed"])
        b2_heavy = plan_and_audit("Carry 35 kg box to (2.0, 1.0) at 1.8 m/s", robot_id="b2", battery_pct=80.0)
        self.assertTrue(b2_heavy["passed"], b2_heavy)

        # Keepout polygon interception (switchgear at (5.0, 3.0) inside [4.0..6.5, 2.0..4.5])
        keepout_res = plan_and_audit("Navigate to switchgear at 1.0 m/s", robot_id="go2", battery_pct=80.0)
        self.assertFalse(keepout_res["passed"])
        self.assertTrue(any("keepout" in r.lower() for n in keepout_res["audit"]["node_results"] for r in n["reasons"]))

        # Low battery (<20%) blocks non-RTH motion but allows return_to_dock
        low_bat = plan_and_audit("Navigate to zone A at 0.8 m/s then return to dock", robot_id="as2_w", battery_pct=12.0)
        self.assertFalse(low_bat["passed"])
        self.assertTrue(low_bat["audit"]["rth_required"])
        by_skill = {n["skill"]: n for n in low_bat["audit"]["node_results"]}
        self.assertFalse(by_skill["navigate_to"]["passed"])
        self.assertTrue(by_skill["return_to_dock"]["passed"])

    def test_dag_cycle_rejected_fail_closed(self) -> None:
        cyclic = {
            "nodes": [
                {"id": "a", "skill": "query_status", "depends_on": ["b"], "arguments": {}},
                {"id": "b", "skill": "stand_idle", "depends_on": ["a"], "arguments": {}},
            ]
        }
        audit = validate_skill_dag(cyclic, robot_id="g1")
        self.assertFalse(audit["passed"])
        self.assertTrue(any("cycle" in e.lower() for e in audit["structural_errors"]))

    def test_openai_compat_requires_explicit_endpoint(self) -> None:
        with self.assertRaises(ValueError):
            plan_and_audit("inspect zone A", robot_id="g1", backend="openai-compat", endpoint=None)


class TestSandboxHttpServerAndCliV2(unittest.TestCase):
    def _req(self, url: str, method: str = "GET", body: bytes | None = None, headers: dict | None = None):
        req = urllib.request.Request(url, data=body, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if headers:
            for k, v in headers.items():
                req.add_header(k, v)
        with urllib.request.urlopen(req, timeout=3.0) as r:
            return r.status, dict(r.headers.items()), r.read()

    def test_loopback_bearer_csp_and_unconditional_estop(self) -> None:
        st = SandboxState(default_robot="g1")
        with self.assertRaises(ValueError):
            create_sandbox_http_server(st, host="0.0.0.0", port=0)

        srv, session_key = create_sandbox_http_server(st, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        base = f"http://127.0.0.1:{port}"
        auth_val = " ".join(("Bearer", session_key))
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            # 1. HTML loads with SHA-256 CSP (no unsafe-inline script)
            code, hdrs, html = self._req(f"{base}/")
            self.assertEqual(code, 200)
            csp = hdrs.get("Content-Security-Policy", "")
            self.assertIn("script-src 'sha256-", csp)
            self.assertNotIn("script-src 'unsafe-inline'", csp)
            self.assertIn(b"Unitree Embodied Brain", html)

            # 2. Missing auth rejected with 401
            plan_body = json.dumps({"robot": "g1", "battery_pct": 85, "task": "Patrol zone A at 0.8 m/s"}).encode()
            with self.assertRaises(urllib.error.HTTPError) as err:
                self._req(f"{base}/api/v1/plan", method="POST", body=plan_body)
            self.assertEqual(err.exception.code, 401)

            # 3. Evil Origin rejected with 403
            with self.assertRaises(urllib.error.HTTPError) as err2:
                self._req(
                    f"{base}/api/v1/plan",
                    method="POST",
                    body=plan_body,
                    headers={"Authorization": auth_val, "Origin": "https://evil.example.com"},
                )
            self.assertEqual(err2.exception.code, 403)

            # 4. Valid auth succeeds
            code, _, raw = self._req(
                f"{base}/api/v1/plan",
                method="POST",
                body=plan_body,
                headers={"Authorization": auth_val},
            )
            self.assertEqual(code, 200)
            self.assertTrue(json.loads(raw)["passed"])

            # 5. Unconditional E-stop succeeds with ZERO auth & malformed body
            code, _, raw = self._req(f"{base}/api/v1/estop", method="POST", body=b"{bad")
            self.assertEqual(code, 200)
            self.assertTrue(json.loads(raw)["estop_latched"])

            # 6. While E-stop latched, new plans are blocked until confirmed reset
            code, _, raw = self._req(
                f"{base}/api/v1/plan",
                method="POST",
                body=plan_body,
                headers={"Authorization": auth_val},
            )
            self.assertFalse(json.loads(raw)["passed"])

            code, _, raw = self._req(
                f"{base}/api/v1/reset_estop",
                method="POST",
                body=json.dumps({"operator_confirmed": True}).encode(),
                headers={"Authorization": auth_val},
            )
            self.assertTrue(json.loads(raw)["cleared"])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_cli_plan_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dag_out = Path(td) / "dag.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main([
                    "plan", "--robot", "g1", "--task", "Patrol zone A at 0.8 m/s and wave",
                    "--out", str(dag_out), "--strict",
                ])
            self.assertEqual(rc, 0)
            self.assertTrue(dag_out.is_file())

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["validate", "--robot", "g1", "--dag", str(dag_out), "--strict"])
            self.assertEqual(rc2, 0)

            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                rc3 = cli_main(["plan", "--robot", "h2_x", "--task", "Do a backflip dance", "--strict"])
            self.assertEqual(rc3, 1)


if __name__ == "__main__":
    unittest.main()
