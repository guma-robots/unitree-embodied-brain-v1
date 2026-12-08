"""Embodied task planner: zero-key deterministic NL->DAG + opt-in local Ollama / OpenAI-compatible LLM.

Default backend is strictly 'deterministic' (100% offline, zero API keys, zero network I/O).
Opt-in LLM backends ('ollama', 'openai-compat') ONLY send requests when explicitly requested,
and every returned DAG is unconditionally filtered through validate_skill_dag().
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .robot_safety import DEFAULT_KEEPOUT_ZONES, resolve_robot_profile, validate_skill_dag

MAX_LLM_RESPONSE_BYTES = 256 * 1024

_NAMED_WAYPOINTS: Dict[str, Tuple[float, float]] = {
    "zone a": (2.0, 1.0),
    "area a": (2.0, 1.0),
    "a区": (2.0, 1.0),
    "zone b": (3.0, 3.0),
    "area b": (3.0, 3.0),
    "b区": (3.0, 3.0),
    "station": (7.5, 1.5),
    "switchgear": (5.0, 3.0),   # Intentionally inside default keepout zone for safety testing!
    "禁区": (5.0, 3.0),
    "高压区": (5.0, 3.0),
}


def _extract_max_float(pattern: str, text: str) -> Optional[float]:
    """Extract the conservative worst-case (maximum) complete numeric token matching pattern."""
    vals: List[float] = []
    for m in re.finditer(pattern, text, flags=re.IGNORECASE):
        try:
            vals.append(float(m.group(1)))
        except ValueError:
            continue
    return max(vals) if vals else None


def _extract_xy(text: str) -> Optional[Tuple[float, float]]:
    m = re.search(r"\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)", text)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    low = text.lower()
    # Pick earliest mentioned non-dock waypoint in text (never dictionary order!)
    best_pos: Optional[int] = None
    best_xy: Optional[Tuple[float, float]] = None
    for name, xy in _NAMED_WAYPOINTS.items():
        pos = low.find(name)
        if pos >= 0 and (best_pos is None or pos < best_pos):
            best_pos = pos
            best_xy = xy
    return best_xy


def plan_deterministic(task_text: str, robot_id: str) -> Dict[str, Any]:
    """Deterministically compile an English/Chinese natural-language task into a structured Skill DAG."""
    if not isinstance(task_text, str) or not task_text.strip():
        raise ValueError("Task description must be a non-empty string.")
    profile = resolve_robot_profile(robot_id)
    text = task_text.strip()
    low = text.lower()

    speed = _extract_max_float(r"(?<![0-9.-])(-?\d+(?:\.\d+)?)\s*m/s", text)
    payload = _extract_max_float(r"(?<![0-9.-])(-?\d+(?:\.\d+)?)\s*kg", text)
    xy = _extract_xy(text)

    nodes: List[Dict[str, Any]] = []

    def _add(skill: str, args: Dict[str, Any], depends_on: Optional[List[str]] = None) -> str:
        nid = f"step_{len(nodes) + 1}_{skill}"
        deps = depends_on if depends_on is not None else ([nodes[-1]["id"]] if nodes else [])
        nodes.append({"id": nid, "skill": skill, "depends_on": deps, "arguments": args})
        return nid

    # Emergency stop intent always takes absolute priority
    if any(k in low for k in ("estop", "e-stop", "emergency stop", "急停", "紧急停止")):
        _add("emergency_stop", {"reason": "operator_nl_request"}, depends_on=[])
        return {"planner_backend": "deterministic", "task": text, "robot_id": profile.robot_id, "nodes": nodes}

    # Initial status check
    _add("query_status", {})

    # High-dynamic / dance / backflip intents (explicitly mapped so H2-X hard safety gate catches them!)
    if any(k in low for k in ("backflip", "空翻", "后空翻")):
        _add("backflip_stunt", {"speed_mps": speed if speed is not None else 2.0})
    if any(k in low for k in ("dance", "跳舞", "群舞", "舞蹈")):
        _add("dance_performance", {"speed_mps": speed if speed is not None else 0.9})
    if any(k in low for k in ("sprint", "奔跑", "冲刺")):
        _add("high_dynamic_sprint", {"speed_mps": speed if speed is not None else 3.0})

    wants_dock = any(k in low for k in ("return", "dock", "charger", "rth", "返航", "回充", "充电桩"))
    wants_nav = xy is not None or any(k in low for k in ("go to", "navigate", "patrol", "walk", "deliver", "carry", "前往", "巡检", "搬运", "走到"))

    # Emit navigate_to ONLY when a non-dock destination or general nav/patrol (not dock-only RTH!) is requested
    if xy is not None or (wants_nav and not wants_dock):
        tx, ty = xy if xy is not None else (2.0, 1.0)
        nav_args: Dict[str, Any] = {
            "target_x": tx,
            "target_y": ty,
            "speed_mps": speed if speed is not None else min(0.8, profile.max_speed_mps),
        }
        if payload is not None:
            nav_args["payload_kg"] = payload
        _add("navigate_to", nav_args)

    # Carry / pick / place intents
    if any(k in low for k in ("pick", "grasp", "抓取", "拿起")):
        _add("pick_object", {"payload_kg": payload if payload is not None else 1.0})
    if any(k in low for k in ("carry", "deliver", "搬运", "运送")) and payload is not None:
        _add("carry_payload", {"payload_kg": payload, "speed_mps": speed if speed is not None else min(0.8, profile.max_speed_mps)})
    if any(k in low for k in ("place", "drop", "放下")):
        _add("place_object", {"payload_kg": payload if payload is not None else 1.0})

    # Inspection intent
    if any(k in low for k in ("inspect", "check", "thermal", "巡检", "检查", "测温")):
        _add("inspect_target", {"target": "zone_target"})

    # Greeting / wave intent
    if any(k in low for k in ("wave", "greet", "hello", "招手", "挥手", "打招呼")):
        _add("wave_greeting", {"hand": "right"})

    # Return to dock / RTH intent
    if wants_dock:
        _add("return_to_dock", {"target_x": 0.0, "target_y": 0.0, "speed_mps": min(0.6, profile.max_speed_mps)})

    if len(nodes) == 1:
        _add("stand_idle", {})

    return {
        "planner_backend": "deterministic",
        "task": text,
        "robot_id": profile.robot_id,
        "nodes": nodes,
    }


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"Redirects disabled for LLM safety ({code})", headers, fp)


def _validate_endpoint_url(url: str, backend: str, has_credentials: bool = False) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid LLM endpoint URL (expected http/https with host): {url!r}")
    host = (parsed.hostname or "").lower()
    is_loopback = host in ("127.0.0.1", "localhost", "::1")
    if backend == "ollama" and not is_loopback:
        raise ValueError(f"Local Ollama backend requires loopback host (127.0.0.1/localhost), got {host!r}.")
    if has_credentials and not is_loopback and parsed.scheme != "https":
        raise ValueError("Non-loopback credential-bearing LLM endpoints must use https://.")
    return url.strip()


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    s = raw_text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.S).strip()
    start = s.find("{")
    end = s.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("LLM response did not contain a JSON object.")
    obj = json.loads(s[start : end + 1])
    if not isinstance(obj, dict):
        raise ValueError("Parsed LLM DAG must be a JSON object.")
    return obj


def _plan_via_http_llm(
    task_text: str,
    robot_id: str,
    backend: str,
    endpoint: str,
    model: str,
    api_key_env: Optional[str] = None,
    timeout_s: float = 15.0,
) -> Dict[str, Any]:
    """Opt-in local Ollama or OpenAI-compatible planner (no redirects, no ambient proxies, strict bounds)."""
    key_val = os.environ.get(api_key_env, "").strip() if api_key_env else ""
    url = _validate_endpoint_url(endpoint, backend=backend, has_credentials=bool(key_val))
    profile = resolve_robot_profile(robot_id)
    sys_prompt = (
        f"You are a robotics task planner for {profile.display_name}. "
        'Respond ONLY with a JSON object: {"nodes":[{"id":"step_1","skill":"navigate_to","depends_on":[],"arguments":{"target_x":2.0,"target_y":1.0,"speed_mps":0.8}}]}.'
    )
    headers = {"Content-Type": "application/json"}
    if backend == "ollama":
        body = json.dumps({
            "model": model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": task_text},
            ],
        }).encode("utf-8")
    elif backend == "openai-compat":
        if key_val:
            headers["Authorization"] = " ".join(("Bearer", key_val))
        body = json.dumps({
            "model": model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": task_text},
            ],
        }).encode("utf-8")
    else:
        raise ValueError(f"Unsupported LLM backend: {backend!r}")

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with opener.open(req, timeout=timeout_s) as resp:
            raw = resp.read(MAX_LLM_RESPONSE_BYTES + 1)
            if len(raw) > MAX_LLM_RESPONSE_BYTES:
                raise ValueError("LLM response exceeded 256 KB safety cap.")
            parsed = json.loads(raw.decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"LLM backend {backend!r} request failed: {exc}") from exc

    if not isinstance(parsed, dict):
        raise RuntimeError("LLM provider returned non-object JSON envelope.")
    if backend == "ollama":
        msg = parsed.get("message")
        content = msg.get("content", "") if isinstance(msg, dict) else ""
    else:
        choices = parsed.get("choices")
        first = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
        msg = first.get("message")
        content = msg.get("content", "") if isinstance(msg, dict) else ""

    dag = _extract_json_object(str(content))
    dag["planner_backend"] = backend
    dag["task"] = task_text
    dag["robot_id"] = profile.robot_id
    return dag


def plan_and_audit(
    task_text: str,
    robot_id: str = "g1",
    battery_pct: float = 85.0,
    backend: str = "deterministic",
    endpoint: Optional[str] = None,
    model: str = "qwen2.5:7b",
    api_key_env: Optional[str] = None,
    estop_latched: bool = False,
) -> Dict[str, Any]:
    """Generate a Skill DAG via chosen backend and ALWAYS audit it through the hard safety gate."""
    if backend == "deterministic":
        dag = plan_deterministic(task_text, robot_id=robot_id)
    elif backend == "ollama":
        ep = endpoint or "http://127.0.0.1:11434/api/chat"
        dag = _plan_via_http_llm(task_text, robot_id=robot_id, backend="ollama", endpoint=ep, model=model)
    elif backend == "openai-compat":
        if not endpoint:
            raise ValueError("--endpoint is required when using --backend openai-compat.")
        dag = _plan_via_http_llm(
            task_text,
            robot_id=robot_id,
            backend="openai-compat",
            endpoint=endpoint,
            model=model,
            api_key_env=api_key_env,
        )
    else:
        raise ValueError(f"Unsupported backend {backend!r}; expected deterministic, ollama, or openai-compat.")

    audit = validate_skill_dag(
        dag,
        robot_id=robot_id,
        battery_pct=battery_pct,
        keepout_zones=DEFAULT_KEEPOUT_ZONES,
        estop_latched=estop_latched,
    )
    return {
        "schema": "unitree_embodied_plan_and_audit/2.0",
        "planner_backend": backend,
        "task": task_text,
        "dag": dag,
        "audit": audit,
        "passed": audit["passed"],
    }
