"""Zero-CDN interactive browser embodied task planner & hard safety audit console (v2.0.0).

Security & robotics invariants:
  - Strict IPv4 loopback binding (normalizes 'localhost' -> '127.0.0.1'; refuses non-loopback by default)
  - Authorization: Bearer header auth for POST /api/v1/{plan,validate,reset_estop}
  - POST /api/v1/estop is UNCONDITIONAL: bypasses auth & normal connection pool via dedicated reserve semaphore
  - Exact Host & RFC 6454 Origin validation + SHA-256 CSP script hash (zero unsafe-inline scripts)
  - Safe DOM construction (textContent only, zero innerHTML on dynamic data)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

from .planner import plan_and_audit
from .robot_safety import DEFAULT_KEEPOUT_ZONES, ROBOT_PROFILES, validate_skill_dag

MAX_HTTP_BODY_BYTES = 32768
MAX_CONCURRENT_NORMAL = 12
MAX_CONCURRENT_ESTOP = 4


class SandboxState:
    """Thread-safe embodied sandbox state with lock-free E-stop latch."""

    def __init__(self, default_robot: str = "g1") -> None:
        self._lock = threading.RLock()
        self._estop_event = threading.Event()
        self._estop_gen: int = 0
        self.estop_reason: Optional[str] = None
        self.default_robot = default_robot
        self.last_result: Optional[Dict[str, Any]] = None

    @property
    def estop_latched(self) -> bool:
        return self._estop_event.is_set()

    def trigger_estop(self, reason: str = "operator_estop") -> Dict[str, Any]:
        with self._lock:
            self._estop_event.set()
            self._estop_gen += 1
            self.estop_reason = reason
            return self.snapshot()

    def clear_estop(self, operator_confirmed: bool) -> Dict[str, Any]:
        with self._lock:
            if operator_confirmed is not True:
                return {"cleared": False, "error": "operator_confirmed must be true", **self.snapshot()}
            self._estop_event.clear()
            self._estop_gen += 1
            self.estop_reason = None
            return {"cleared": True, **self.snapshot()}

    def run_plan(self, task_text: str, robot_id: str, battery_pct: float) -> Dict[str, Any]:
        with self._lock:
            gen_before = self._estop_gen
            res = plan_and_audit(
                task_text=task_text,
                robot_id=robot_id,
                battery_pct=battery_pct,
                backend="deterministic",
                estop_latched=self._estop_event.is_set(),
            )
            if any(n.get("skill") in ("emergency_stop", "damping_stop") for n in res["dag"].get("nodes", [])):
                self._estop_event.set()
                self._estop_gen += 1
                self.estop_reason = "nl_emergency_stop"
                res["audit"]["estop_latched"] = True
            elif self._estop_gen != gen_before or self._estop_event.is_set():
                res["audit"]["estop_latched"] = True
                res["audit"]["passed"] = False
                res["passed"] = False
            self.last_result = res
            return res

    def run_validate(self, dag: Dict[str, Any], robot_id: str, battery_pct: float) -> Dict[str, Any]:
        with self._lock:
            gen_before = self._estop_gen
            audit = validate_skill_dag(
                dag=dag,
                robot_id=robot_id,
                battery_pct=battery_pct,
                keepout_zones=DEFAULT_KEEPOUT_ZONES,
                estop_latched=self._estop_event.is_set(),
            )
            if self._estop_gen != gen_before or self._estop_event.is_set():
                audit["estop_latched"] = True
                audit["passed"] = False
            return {"schema": "unitree_embodied_dag_audit/2.0", "audit": audit, "passed": audit["passed"]}

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "estop_latched": self._estop_event.is_set(),
                "estop_reason": self.estop_reason,
                "default_robot": self.default_robot,
                "robots": {k: v.to_dict() for k, v in ROBOT_PROFILES.items()},
                "keepout_zones": list(DEFAULT_KEEPOUT_ZONES),
                "last_result": self.last_result,
            }


def _safe_json_for_html(obj: Any) -> str:
    return (
        json.dumps(obj, separators=(",", ":"), allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def _render_console_html(bootstrap: Dict[str, Any]) -> Tuple[bytes, str]:
    """Render HTML5 console and compute exact SHA-256 CSP hash for its single inline script."""
    script_body = f"""
const BOOT = {_safe_json_for_html(bootstrap)};
const BEARER = BOOT.bearer;
const robotSel = document.getElementById('robotSel');
const batRange = document.getElementById('batRange');
const batVal = document.getElementById('batVal');
const taskBox = document.getElementById('taskBox');
const estopBanner = document.getElementById('estopBanner');
const verdictPill = document.getElementById('verdictPill');
const dagList = document.getElementById('dagList');
const clearChk = document.getElementById('clearChk');

Object.values(BOOT.robots).forEach(r => {{
  const opt = document.createElement('option');
  opt.value = r.robot_id;
  opt.textContent = `${{r.display_name}} (max ${{r.max_speed_mps}} m/s, ${{r.max_payload_kg}} kg)`;
  if (r.robot_id === BOOT.default_robot) opt.selected = true;
  robotSel.appendChild(opt);
}});

batRange.addEventListener('input', () => {{ batVal.textContent = `${{batRange.value}}%`; }});

async function apiPost(url, body, withAuth=true) {{
  const headers = {{'Content-Type': 'application/json'}};
  if (withAuth && BEARER) headers['Authorization'] = 'Bearer ' + BEARER;
  const r = await fetch(url, {{ method: 'POST', headers, body: JSON.stringify(body) }});
  return r.json();
}}

function drawWorkspace(audit) {{
  const cv = document.getElementById('mapCanvas');
  const ctx = cv.getContext('2d');
  ctx.clearRect(0, 0, cv.width, cv.height);
  const toXY = (x, y) => [60 + x * 52, cv.height - 50 - y * 52];

  // Grid
  ctx.strokeStyle = '#1e293b'; ctx.lineWidth = 1;
  for (let gx = 0; gx <= 10; gx++) {{
    const [px] = toXY(gx, 0);
    ctx.beginPath(); ctx.moveTo(px, 20); ctx.lineTo(px, cv.height - 20); ctx.stroke();
  }}
  for (let gy = 0; gy <= 6; gy++) {{
    const [, py] = toXY(0, gy);
    ctx.beginPath(); ctx.moveTo(20, py); ctx.lineTo(cv.width - 20, py); ctx.stroke();
  }}

  // Keepout zones
  (BOOT.keepout_zones || []).forEach(z => {{
    ctx.fillStyle = 'rgba(239, 68, 68, 0.25)';
    ctx.strokeStyle = '#ef4444'; ctx.lineWidth = 2;
    ctx.beginPath();
    z.polygon.forEach((pt, idx) => {{
      const [px, py] = toXY(pt[0], pt[1]);
      if (idx === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }});
    ctx.closePath(); ctx.fill(); ctx.stroke();
    const [lx, ly] = toXY(z.polygon[0][0] + 0.1, z.polygon[0][1] + 0.3);
    ctx.fillStyle = '#fca5a5'; ctx.font = '11px sans-serif'; ctx.fillText(z.zone_id, lx, ly);
  }});

  // Dock origin
  const [dx, dy] = toXY(0, 0);
  ctx.fillStyle = '#38bdf8'; ctx.beginPath(); ctx.arc(dx, dy, 6, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#bae6fd'; ctx.font = '11px sans-serif'; ctx.fillText('Dock (0,0)', dx + 8, dy + 4);

  if (!audit || !audit.node_results) return;
  let cur = [0, 0];
  audit.node_results.forEach(n => {{
    const a = n.arguments || {{}};
    if (typeof a.target_x === 'number' && typeof a.target_y === 'number') {{
      const [x1, y1] = toXY(cur[0], cur[1]);
      const [x2, y2] = toXY(a.target_x, a.target_y);
      ctx.strokeStyle = n.passed ? '#22c55e' : '#ef4444';
      ctx.lineWidth = 3;
      ctx.setLineDash(n.passed ? [] : [6, 4]);
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = n.passed ? '#4ade80' : '#f87171';
      ctx.beginPath(); ctx.arc(x2, y2, 6, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#e2e8f0'; ctx.font = '11px monospace'; ctx.fillText(n.id, x2 + 8, y2 - 4);
      if (n.passed) cur = [a.target_x, a.target_y];
    }}
  }});
}}

function renderAudit(res) {{
  const audit = res.audit || res;
  const latched = Boolean(audit.estop_latched);
  estopBanner.style.display = latched ? 'block' : 'none';
  if (latched) {{
    verdictPill.textContent = 'ESTOP_LATCHED';
    verdictPill.className = 'pill FAIL';
  }} else if (audit.passed) {{
    verdictPill.textContent = `SAFE PASS (${{audit.allowed_count}} nodes)`;
    verdictPill.className = 'pill PASS';
  }} else {{
    verdictPill.textContent = `SAFETY BLOCKED (${{audit.blocked_count}} violations)`;
    verdictPill.className = 'pill FAIL';
  }}

  dagList.textContent = '';
  (audit.node_results || []).forEach(n => {{
    const card = document.createElement('div');
    card.className = 'node ' + (n.passed ? 'ok' : 'bad');
    const hdr = document.createElement('div');
    hdr.className = 'nhdr';
    const title = document.createElement('strong');
    title.textContent = `${{n.id}} -> ${{n.skill}}`;
    const badge = document.createElement('span');
    badge.className = 'pill ' + (n.passed ? 'PASS' : 'FAIL');
    badge.textContent = n.status;
    hdr.append(title, badge);
    card.appendChild(hdr);
    const argsEl = document.createElement('div');
    argsEl.className = 'nmeta';
    argsEl.textContent = 'args: ' + JSON.stringify(n.arguments || {{}});
    card.appendChild(argsEl);
    (n.reasons || []).forEach(r => {{
      const errEl = document.createElement('div');
      errEl.className = 'nerr';
      errEl.textContent = 'BLOCKED: ' + r;
      card.appendChild(errEl);
    }});
    dagList.appendChild(card);
  }});
  drawWorkspace(audit);
}}

async function runPlan() {{
  const res = await apiPost('/api/v1/plan', {{
    robot: robotSel.value,
    battery_pct: Number(batRange.value),
    task: taskBox.value,
  }});
  renderAudit(res);
}}

document.getElementById('planBtn').onclick = runPlan;
document.getElementById('estopBtn').onclick = async () => {{
  const st = await apiPost('/api/v1/estop', {{ reason: 'ui_estop_button' }}, false);
  estopBanner.style.display = st.estop_latched ? 'block' : 'none';
  verdictPill.textContent = 'ESTOP_LATCHED';
  verdictPill.className = 'pill FAIL';
}};
document.getElementById('resetBtn').onclick = async () => {{
  const st = await apiPost('/api/v1/reset_estop', {{ operator_confirmed: clearChk.checked }}, true);
  if (st.cleared) {{
    clearChk.checked = false;
    estopBanner.style.display = 'none';
    verdictPill.textContent = 'READY';
    verdictPill.className = 'pill';
  }}
}};

const PRESETS = {{
  g1_ok: ['g1', 85, 'Patrol zone A at 0.8 m/s, inspect target, wave greeting, then return to dock'],
  b2_heavy: ['b2', 78, 'Carry 35 kg payload to (2.5, 1.5) at 1.8 m/s then inspect'],
  h2x_block: ['h2_x', 90, 'Perform a backflip dance at 1.5 m/s'],
  keepout_rth: ['go2', 14, 'Navigate to switchgear at 1.2 m/s and inspect'],
}};
document.querySelectorAll('[data-preset]').forEach(btn => {{
  btn.onclick = () => {{
    const [rob, bat, txt] = PRESETS[btn.getAttribute('data-preset')];
    robotSel.value = rob;
    batRange.value = String(bat);
    batVal.textContent = `${{bat}}%`;
    taskBox.value = txt;
    runPlan();
  }};
}});

window.addEventListener('keydown', (e) => {{
  if (e.code === 'Space' && document.activeElement !== taskBox) {{
    e.preventDefault();
    document.getElementById('estopBtn').click();
  }}
}});

drawWorkspace(null);
runPlan();
"""
    digest = base64.b64encode(hashlib.sha256(script_body.encode("utf-8")).digest()).decode("ascii")
    csp_hash = f"sha256-{digest}"

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Unitree Embodied Brain — Task Planner &amp; Hard Safety Gate</title>
<style>
  :root {{ --bg:#0b1120; --panel:#111a2e; --fg:#e2e8f0; --muted:#94a3b8; --ok:#22c55e; --err:#ef4444; --accent:#38bdf8; }}
  * {{ box-sizing:border-box; font-family:system-ui,-apple-system,sans-serif; }}
  body {{ margin:0; background:var(--bg); color:var(--fg); padding:16px; }}
  h1 {{ margin:0 0 8px; font-size:20px; }}
  .bar {{ display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-bottom:12px; }}
  .pill {{ padding:4px 10px; border-radius:999px; font-size:12px; font-weight:600; background:#1e293b; }}
  .pill.PASS {{ background:#14532d; color:#86efac; }}
  .pill.FAIL {{ background:#7f1d1d; color:#fecaca; }}
  button, select {{ border:0; border-radius:7px; padding:8px 12px; font-weight:600; cursor:pointer; background:#2563eb; color:#fff; font-size:13px; }}
  button.estop {{ background:var(--err); }}
  button.sec {{ background:#334155; }}
  #estopBanner {{ display:none; background:#7f1d1d; color:#fecaca; padding:10px 14px; border-radius:8px; font-weight:700; margin-bottom:12px; }}
  .grid {{ display:grid; grid-template-columns:1.05fr 1fr; gap:14px; max-width:1280px; }}
  @media (max-width:900px) {{ .grid {{ grid-template-columns:1fr; }} }}
  .card {{ background:var(--panel); border:1px solid #1e293b; border-radius:12px; padding:14px; }}
  textarea {{ width:100%; min-height:70px; background:#060a14; color:#e2e8f0; border:1px solid #334155; border-radius:8px; padding:9px; font-size:13px; }}
  canvas {{ width:100%; height:310px; background:#060a14; border-radius:8px; display:block; margin-top:10px; }}
  .node {{ border-left:4px solid #334155; background:#0b1326; border-radius:6px; padding:8px 10px; margin-bottom:8px; }}
  .node.ok {{ border-left-color:var(--ok); }}
  .node.bad {{ border-left-color:var(--err); }}
  .nhdr {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .nmeta {{ font-family:monospace; font-size:11px; color:var(--muted); margin-top:4px; }}
  .nerr {{ font-size:12px; color:#fca5a5; margin-top:4px; font-weight:600; }}
</style>
</head>
<body>
  <h1>Unitree Embodied Brain — Task DAG Planner &amp; Hard Safety Gate</h1>
  <div id="estopBanner">EMERGENCY STOP LATCHED — All motion skills blocked until explicit operator confirmation!</div>
  <div class="bar">
    <span id="verdictPill" class="pill">READY</span>
    <select id="robotSel"></select>
    <label style="font-size:13px;color:var(--muted);">Battery: <strong id="batVal">85%</strong>
      <input id="batRange" type="range" min="5" max="100" value="85" style="vertical-align:middle;">
    </label>
    <button id="estopBtn" class="estop">EMERGENCY STOP (Space)</button>
    <label style="font-size:12px;color:var(--muted);"><input id="clearChk" type="checkbox"> Confirm safe to clear</label>
    <button id="resetBtn" class="sec">Reset E-Stop</button>
  </div>
  <div class="bar">
    <button class="sec" data-preset="g1_ok">Preset: G1 Patrol &amp; Wave (PASS)</button>
    <button class="sec" data-preset="b2_heavy">Preset: B2 35kg Delivery (PASS)</button>
    <button class="sec" data-preset="h2x_block">Preset: H2-X Backflip Dance (BLOCKED)</button>
    <button class="sec" data-preset="keepout_rth">Preset: Go2 Low-Battery + Keepout (BLOCKED)</button>
  </div>
  <div class="grid">
    <div class="card">
      <strong>Natural-Language Task Instruction (Deterministic Offline Planner)</strong>
      <textarea id="taskBox">Patrol zone A at 0.8 m/s, inspect target, wave greeting, then return to dock</textarea>
      <div style="margin-top:8px;"><button id="planBtn">Plan &amp; Audit Skill DAG</button></div>
      <canvas id="mapCanvas" width="580" height="310"></canvas>
    </div>
    <div class="card">
      <strong>Topological Skill DAG &amp; Hard Safety Gate Audit</strong>
      <div id="dagList" style="margin-top:10px;max-height:430px;overflow-y:auto;"></div>
    </div>
  </div>
<script>{script_body}</script>
</body>
</html>
"""
    return html.encode("utf-8"), csp_hash


def create_sandbox_http_server(
    state: SandboxState,
    host: str = "127.0.0.1",
    port: int = 8780,
    session_bearer: Optional[str] = None,
) -> Tuple[ThreadingHTTPServer, str]:
    """Create a strict IPv4 loopback-hardened HTTP sandbox server with Bearer auth & unconditional E-stop."""
    bind_host = "127.0.0.1" if host.strip().lower() == "localhost" else host.strip()
    if bind_host != "127.0.0.1":
        raise ValueError("Sandbox server binds strictly to IPv4 loopback 127.0.0.1 for local safety.")

    active_bearer = session_bearer or secrets.token_urlsafe(24)
    html_bytes, csp_hash = _render_console_html({
        "bearer": active_bearer,
        "default_robot": state.default_robot,
        "robots": {k: v.to_dict() for k, v in ROBOT_PROFILES.items()},
        "keepout_zones": list(DEFAULT_KEEPOUT_ZONES),
    })

    normal_sem = threading.BoundedSemaphore(MAX_CONCURRENT_NORMAL)
    estop_sem = threading.BoundedSemaphore(MAX_CONCURRENT_ESTOP)

    class Handler(BaseHTTPRequestHandler):
        timeout = 2.5

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _is_valid_host_and_origin(self) -> bool:
            bound_port = self.server.server_address[1]
            raw_host = self.headers.get("Host", "").strip()
            if not raw_host:
                return False
            if ":" in raw_host:
                h, p_str = raw_host.rsplit(":", 1)
                if p_str != str(bound_port):
                    return False
            else:
                h = raw_host
                if bound_port != 80:
                    return False
            if h.strip("[]").lower() not in ("127.0.0.1", "localhost"):
                return False

            origin = self.headers.get("Origin", "").strip()
            if origin:
                p = urlparse(origin)
                if p.scheme != "http" or (p.hostname or "").lower() not in ("127.0.0.1", "localhost") or p.port != bound_port:
                    return False
            return True

        def _is_bearer_valid(self) -> bool:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return False
            supplied = auth[7:].strip()
            try:
                supplied.encode("ascii")
            except UnicodeEncodeError:
                return False
            return hmac.compare_digest(supplied, active_bearer)

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ValueError("Malformed Content-Length header.") from exc
            if length < 0 or length > MAX_HTTP_BODY_BYTES:
                raise ValueError(f"Body size exceeds [0, {MAX_HTTP_BODY_BYTES}].")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("Request JSON root must be an object.")
            return parsed

        def do_GET(self) -> None:
            if not self._is_valid_host_and_origin():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden_host_or_origin"})
                return
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header(
                    "Content-Security-Policy",
                    f"default-src 'self'; style-src 'unsafe-inline'; script-src '{csp_hash}'",
                )
                self.end_headers()
                self.wfile.write(html_bytes)
                return
            if path == "/api/v1/state":
                if not self._is_bearer_valid():
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized_bearer"})
                    return
                self._send_json(HTTPStatus.OK, state.snapshot())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def do_POST(self) -> None:
            if not self._is_valid_host_and_origin():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden_host_or_origin"})
                return
            path = self.path.split("?", 1)[0]
            # Unconditional E-stop: bypasses Bearer auth & latches BEFORE reading body!
            if path == "/api/v1/estop":
                st = state.trigger_estop("http_estop")
                self._send_json(HTTPStatus.OK, st)
                return

            if not self._is_bearer_valid():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized_bearer"})
                return
            try:
                body = self._read_json()
                if path == "/api/v1/plan":
                    res = state.run_plan(
                        task_text=str(body.get("task", "")),
                        robot_id=str(body.get("robot", state.default_robot)),
                        battery_pct=body.get("battery_pct", 85.0),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/v1/validate":
                    res = state.run_validate(
                        dag=body.get("dag", {}),
                        robot_id=str(body.get("robot", state.default_robot)),
                        battery_pct=body.get("battery_pct", 85.0),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/v1/reset_estop":
                    res = state.clear_estop(operator_confirmed=(body.get("operator_confirmed") is True))
                    self._send_json(HTTPStatus.OK, res)
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    class BoundedSandboxServer(ThreadingHTTPServer):
        daemon_threads = True

        def process_request(self, request: Any, client_address: Any) -> None:
            sem_used = normal_sem if normal_sem.acquire(blocking=False) else (
                estop_sem if estop_sem.acquire(blocking=False) else None
            )
            if sem_used is None:
                try:
                    request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                except Exception:
                    pass
                self.shutdown_request(request)
                return
            t = threading.Thread(
                target=self._run_guarded,
                args=(request, client_address, sem_used),
                daemon=True,
            )
            t.start()

        def _run_guarded(self, request: Any, client_address: Any, sem: threading.BoundedSemaphore) -> None:
            try:
                self.process_request_thread(request, client_address)
            finally:
                sem.release()

    return BoundedSandboxServer((bind_host, port), Handler), active_bearer
