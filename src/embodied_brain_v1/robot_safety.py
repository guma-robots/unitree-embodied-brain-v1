"""Per-robot Unitree hard safety envelopes & fail-closed Skill DAG validator (v2.0.0).

Enforces deterministic physical safety invariants regardless of planner backend (deterministic or LLM):
  - Acyclic DAG verification (Kahn topological sort, bounded node count <= 64)
  - Robot capability boundaries (e.g. H2-X hard-rejects backflips, dancing & high-dynamic stunts)
  - Speed & payload caps (strict finite non-boolean numeric checks)
  - 2D keepout / no-go zone polygon containment & segment intersection checks
  - Low-battery automatic Return-To-Home (RTH) motion inhibition
  - Unconditional emergency_stop / damping_stop bypass
"""

from __future__ import annotations

import copy
import math
from collections import deque
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

MAX_DAG_NODES = 64
ESTOP_SKILLS = frozenset({"emergency_stop", "damping_stop"})
READ_ONLY_SKILLS = frozenset({"query_status", "query_battery_status", "inspect_target", "stand_idle"})
MOVEMENT_SKILLS = frozenset({"navigate_to", "return_to_dock"})
TRUSTED_DOCK_XY: Tuple[float, float] = (0.0, 0.0)

# Default hazard keepout zone polygon in demo workspace (meters, XY)
DEFAULT_KEEPOUT_ZONES: Tuple[Dict[str, Any], ...] = (
    {
        "zone_id": "hv_switchgear_keepout",
        "label": "High-Voltage Switchgear Exclusion Zone",
        "polygon": [[4.0, 2.0], [6.5, 2.0], [6.5, 4.5], [4.0, 4.5]],
    },
)


@dataclass(frozen=True)
class RobotSafetyProfile:
    robot_id: str
    display_name: str
    morphology: str
    dof: int
    max_speed_mps: float
    max_payload_kg: float
    rth_battery_pct: float
    forbidden_skills: frozenset[str]
    scope_note: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "robot_id": self.robot_id,
            "display_name": self.display_name,
            "morphology": self.morphology,
            "dof": self.dof,
            "max_speed_mps": self.max_speed_mps,
            "max_payload_kg": self.max_payload_kg,
            "rth_battery_pct": self.rth_battery_pct,
            "forbidden_skills": sorted(self.forbidden_skills),
            "scope_note": self.scope_note,
        }


_ROBOT_PROFILES_RAW: Dict[str, RobotSafetyProfile] = {
    "g1": RobotSafetyProfile(
        robot_id="g1",
        display_name="Unitree G1 (29-DoF Humanoid)",
        morphology="humanoid",
        dof=29,
        max_speed_mps=1.2,
        max_payload_kg=2.0,
        rth_battery_pct=20.0,
        forbidden_skills=frozenset({"backflip_stunt"}),
        scope_note="General humanoid locomotion, manipulation & floor-rehearsed choreography.",
    ),
    "go2": RobotSafetyProfile(
        robot_id="go2",
        display_name="Unitree Go2 (12-DoF Quadruped)",
        morphology="quadruped",
        dof=12,
        max_speed_mps=2.5,
        max_payload_kg=7.0,
        rth_battery_pct=20.0,
        forbidden_skills=frozenset({"pick_object", "place_object", "wave_greeting", "backflip_stunt"}),
        scope_note="Agile quadruped patrol & inspection without integrated dual arms.",
    ),
    "b2": RobotSafetyProfile(
        robot_id="b2",
        display_name="Unitree B2 (12-DoF Industrial Quadruped)",
        morphology="quadruped",
        dof=12,
        max_speed_mps=3.0,
        max_payload_kg=40.0,
        rth_battery_pct=20.0,
        forbidden_skills=frozenset({"pick_object", "place_object", "wave_greeting", "backflip_stunt"}),
        scope_note="Heavy-payload industrial patrol & logistics quadruped.",
    ),
    "as2_w": RobotSafetyProfile(
        robot_id="as2_w",
        display_name="Unitree As2-W (Wheeled Quadruped)",
        morphology="wheeled_quadruped",
        dof=16,
        max_speed_mps=3.5,
        max_payload_kg=15.0,
        rth_battery_pct=20.0,
        forbidden_skills=frozenset({"pick_object", "place_object", "wave_greeting", "backflip_stunt"}),
        scope_note="High-efficiency wheeled-leg industrial patrol platform.",
    ),
    "h2_x": RobotSafetyProfile(
        robot_id="h2_x",
        display_name="Unitree H2-X (31-DoF Full-Size Humanoid)",
        morphology="humanoid",
        dof=31,
        max_speed_mps=0.8,
        max_payload_kg=3.0,
        rth_battery_pct=25.0,
        forbidden_skills=frozenset({
            "backflip_stunt",
            "dance_performance",
            "choreo_routine",
            "high_dynamic_sprint",
        }),
        scope_note="Full-size humanoid scoped to bipedal research and static display (no dancing/backflips).",
    ),
}
ROBOT_PROFILES: Mapping[str, RobotSafetyProfile] = MappingProxyType(_ROBOT_PROFILES_RAW)

_ROBOT_ALIASES: Dict[str, str] = {
    "g1": "g1",
    "g1_29dof": "g1",
    "go2": "go2",
    "go2_12dof": "go2",
    "b2": "b2",
    "b2_12dof": "b2",
    "as2": "as2_w",
    "as2-w": "as2_w",
    "as2_w": "as2_w",
    "as2w": "as2_w",
    "h2": "h2_x",
    "h2x": "h2_x",
    "h2-x": "h2_x",
    "h2_x": "h2_x",
    "h2x_31dof": "h2_x",
    "h2_x_31dof": "h2_x",
}

KNOWN_SKILLS = frozenset({
    "stand_idle",
    "query_status",
    "query_battery_status",
    "navigate_to",
    "inspect_target",
    "wave_greeting",
    "pick_object",
    "place_object",
    "carry_payload",
    "return_to_dock",
    "choreo_routine",
    "dance_performance",
    "backflip_stunt",
    "high_dynamic_sprint",
    "emergency_stop",
    "damping_stop",
})


def resolve_robot_profile(robot_id: str) -> RobotSafetyProfile:
    key = _ROBOT_ALIASES.get(str(robot_id).strip().lower())
    if not key:
        raise ValueError(f"Unsupported robot {robot_id!r}; expected one of {sorted(ROBOT_PROFILES)}.")
    return ROBOT_PROFILES[key]


def _is_finite_real(val: Any) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    try:
        return math.isfinite(float(val))
    except OverflowError:
        return False


def _point_in_polygon(px: float, py: float, poly: Sequence[Sequence[float]]) -> bool:
    """Inclusive ray-casting + boundary check for a 2D polygon."""
    n = len(poly)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = float(poly[i][0]), float(poly[i][1])
        xj, yj = float(poly[j][0]), float(poly[j][1])
        # Check on-segment boundary
        dx, dy = xj - xi, yj - yi
        cross = abs((px - xi) * dy - (py - yi) * dx)
        if cross <= 1e-9 and min(xi, xj) - 1e-9 <= px <= max(xi, xj) + 1e-9 and min(yi, yj) - 1e-9 <= py <= max(yi, yj) + 1e-9:
            return True
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def _orient(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _segments_intersect(p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], p4: Tuple[float, float]) -> bool:
    o1 = _orient(p1[0], p1[1], p2[0], p2[1], p3[0], p3[1])
    o2 = _orient(p1[0], p1[1], p2[0], p2[1], p4[0], p4[1])
    o3 = _orient(p3[0], p3[1], p4[0], p4[1], p1[0], p1[1])
    o4 = _orient(p3[0], p3[1], p4[0], p4[1], p2[0], p2[1])
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0):
        return True
    def _on_seg(a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> bool:
        return min(a[0], b[0]) - 1e-9 <= c[0] <= max(a[0], b[0]) + 1e-9 and min(a[1], b[1]) - 1e-9 <= c[1] <= max(a[1], b[1]) + 1e-9
    if abs(o1) <= 1e-9 and _on_seg(p1, p2, p3):
        return True
    if abs(o2) <= 1e-9 and _on_seg(p1, p2, p4):
        return True
    if abs(o3) <= 1e-9 and _on_seg(p3, p4, p1):
        return True
    if abs(o4) <= 1e-9 and _on_seg(p3, p4, p2):
        return True
    return False


def _segment_hits_polygon(p1: Tuple[float, float], p2: Tuple[float, float], poly: Sequence[Sequence[float]]) -> bool:
    if _point_in_polygon(p1[0], p1[1], poly) or _point_in_polygon(p2[0], p2[1], poly):
        return True
    n = len(poly)
    for i in range(n):
        a = (float(poly[i][0]), float(poly[i][1]))
        b = (float(poly[(i + 1) % n][0]), float(poly[(i + 1) % n][1]))
        if _segments_intersect(p1, p2, a, b):
            return True
    return False


def _validate_keepout_zones(zones: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    for idx, z in enumerate(zones):
        if not isinstance(z, Mapping):
            raise ValueError(f"Keepout zone {idx} must be a mapping.")
        poly = z.get("polygon")
        if not isinstance(poly, (list, tuple)) or len(poly) < 3:
            raise ValueError(f"Keepout zone {idx} must have a polygon with >= 3 vertices.")
        pts: List[List[float]] = []
        for v in poly:
            if not isinstance(v, (list, tuple)) or len(v) != 2 or not (_is_finite_real(v[0]) and _is_finite_real(v[1])):
                raise ValueError(f"Keepout zone {idx} contains non-finite vertex {v!r}.")
            x, y = float(v[0]), float(v[1])
            if abs(x) > 500.0 or abs(y) > 500.0:
                raise ValueError(f"Keepout zone {idx} vertex ({x}, {y}) exceeds +/-500 m bound.")
            pts.append([x, y])
        cleaned.append({
            "zone_id": str(z.get("zone_id", f"keepout_{idx}")),
            "label": str(z.get("label", "")),
            "polygon": pts,
        })
    return cleaned


def validate_skill_dag(
    dag: Mapping[str, Any],
    robot_id: str,
    battery_pct: float = 85.0,
    keepout_zones: Optional[Sequence[Mapping[str, Any]]] = None,
    estop_latched: bool = False,
    start_xy: Tuple[float, float] = (0.0, 0.0),
) -> Dict[str, Any]:
    """Audit a Skill DAG fail-closed against topology, robot limits, keepout zones, battery RTH & E-stop."""
    profile = resolve_robot_profile(robot_id)
    if not _is_finite_real(battery_pct) or float(battery_pct) < 0.0 or float(battery_pct) > 100.0:
        raise ValueError(f"battery_pct must be a finite number in [0, 100], got {battery_pct!r}.")
    if not isinstance(start_xy, (tuple, list)) or len(start_xy) != 2 or not (_is_finite_real(start_xy[0]) and _is_finite_real(start_xy[1])):
        raise ValueError(f"start_xy must be a pair of finite numbers, got {start_xy!r}.")
    if not isinstance(dag, Mapping):
        raise ValueError("DAG payload must be a JSON object with a 'nodes' list.")

    raw_nodes = dag.get("nodes")
    if not isinstance(raw_nodes, list) or len(raw_nodes) == 0:
        raise ValueError("DAG must contain a non-empty 'nodes' list.")
    if len(raw_nodes) > MAX_DAG_NODES:
        raise ValueError(f"DAG node count {len(raw_nodes)} exceeds safety limit ({MAX_DAG_NODES}).")

    zones = _validate_keepout_zones(DEFAULT_KEEPOUT_ZONES if keepout_zones is None else keepout_zones)

    # 1. Verify unique node IDs and DAG acyclicity via Kahn's topological sort
    nodes_by_id: Dict[str, Dict[str, Any]] = {}
    in_deg: Dict[str, int] = {}
    children: Dict[str, List[str]] = {}
    ancestors: Dict[str, set[str]] = {}
    structural_errors: List[str] = []

    for idx, n in enumerate(raw_nodes):
        if not isinstance(n, Mapping):
            structural_errors.append(f"Node index {idx} is not a JSON object.")
            continue
        nid = n.get("id")
        if not isinstance(nid, str) or not nid.strip():
            structural_errors.append(f"Node index {idx} has missing/invalid string 'id'.")
            continue
        nid = nid.strip()
        if nid in nodes_by_id:
            structural_errors.append(f"Duplicate DAG node id: {nid!r}.")
            continue
        nodes_by_id[nid] = copy.deepcopy(dict(n))
        in_deg[nid] = 0
        children[nid] = []
        ancestors[nid] = set()

    for nid, n in nodes_by_id.items():
        deps = n.get("depends_on", [])
        if not isinstance(deps, list):
            structural_errors.append(f"Node {nid!r} 'depends_on' must be a list.")
            continue
        for dep in deps:
            if not isinstance(dep, str) or dep not in nodes_by_id:
                structural_errors.append(f"Node {nid!r} depends on unknown node {dep!r}.")
            elif dep == nid:
                structural_errors.append(f"Node {nid!r} cannot depend on itself.")
            else:
                children[dep].append(nid)
                in_deg[nid] += 1

    q = deque([nid for nid, deg in in_deg.items() if deg == 0])
    topo_order: List[str] = []
    while q:
        cur = q.popleft()
        topo_order.append(cur)
        for ch in children[cur]:
            ancestors[ch].add(cur)
            ancestors[ch].update(ancestors[cur])
            in_deg[ch] -= 1
            if in_deg[ch] == 0:
                q.append(ch)

    if len(topo_order) != len(nodes_by_id):
        structural_errors.append("DAG contains a dependency cycle; execution refused fail-closed.")

    # Require deterministic total ordering among pose-changing movement nodes
    move_ids = [nid for nid in topo_order if str(nodes_by_id[nid].get("skill", "")).strip() in MOVEMENT_SKILLS]
    for i in range(len(move_ids)):
        for j in range(i + 1, len(move_ids)):
            a, b = move_ids[i], move_ids[j]
            if a not in ancestors[b] and b not in ancestors[a]:
                structural_errors.append(
                    f"Concurrent movement nodes {a!r} and {b!r} lack explicit dependency ordering (keepout route ambiguous)."
                )

    if structural_errors:
        return {
            "schema": "unitree_embodied_dag_audit/2.0",
            "passed": False,
            "robot": profile.to_dict(),
            "battery_pct": round(float(battery_pct), 1),
            "rth_required": float(battery_pct) < profile.rth_battery_pct,
            "estop_latched": bool(estop_latched),
            "topo_order": topo_order,
            "structural_errors": structural_errors,
            "keepout_zones": copy.deepcopy(zones),
            "node_results": [],
            "blocked_count": len(raw_nodes),
            "allowed_count": 0,
        }

    # 2. Audit every node in topological order (modeling E-stop latch propagation)
    rth_required = float(battery_pct) < profile.rth_battery_pct
    cur_xy = (float(start_xy[0]), float(start_xy[1]))
    running_estop = bool(estop_latched)
    node_results: List[Dict[str, Any]] = []
    blocked_count = 0
    allowed_count = 0

    for nid in topo_order:
        n = nodes_by_id[nid]
        skill = n.get("skill")
        args = n.get("arguments", {})
        deps = n.get("depends_on", [])
        reasons: List[str] = []

        if not isinstance(skill, str) or not skill.strip():
            reasons.append("Missing or non-string skill name.")
            skill_str = ""
        else:
            skill_str = skill.strip()

        if not isinstance(args, Mapping):
            reasons.append("Node 'arguments' must be a JSON object.")
            args = {}

        # Unconditional E-stop priority (must not wait behind depends_on, and latches all subsequent motion)
        if skill_str in ESTOP_SKILLS:
            if deps:
                blocked_count += 1
                node_results.append({
                    "id": nid,
                    "skill": skill_str,
                    "status": "BLOCKED",
                    "passed": False,
                    "reasons": ["E-stop node must be dependency-free (cannot wait behind ordinary skills)."],
                    "arguments": copy.deepcopy(dict(args)),
                })
                running_estop = True
                continue
            running_estop = True
            allowed_count += 1
            node_results.append({
                "id": nid,
                "skill": skill_str,
                "status": "ALLOWED_ESTOP_PRIORITY",
                "passed": True,
                "reasons": [],
                "arguments": copy.deepcopy(dict(args)),
            })
            continue

        if running_estop:
            reasons.append("E-stop is latched (prior or in-DAG E-stop); motion/skills blocked until explicit operator clear.")

        if skill_str not in KNOWN_SKILLS:
            reasons.append(f"Unknown skill {skill_str!r} rejected fail-closed.")

        if skill_str in profile.forbidden_skills:
            reasons.append(
                f"Skill {skill_str!r} is forbidden on {profile.display_name} ({profile.scope_note})."
            )

        if rth_required and skill_str not in READ_ONLY_SKILLS and skill_str != "return_to_dock":
            reasons.append(
                f"Low battery ({battery_pct:.1f}% < {profile.rth_battery_pct:.1f}% RTH threshold): "
                f"non-RTH motion skill {skill_str!r} blocked; execute return_to_dock first."
            )

        # Required safety-critical arguments per movement skill
        if skill_str == "navigate_to":
            for req_k in ("target_x", "target_y", "speed_mps"):
                if req_k not in args:
                    reasons.append(f"navigate_to requires explicit {req_k!r} for safety verification.")
        elif skill_str == "return_to_dock":
            if "speed_mps" not in args:
                reasons.append("return_to_dock requires explicit 'speed_mps' for safety verification.")
            # Reject caller-supplied destination override away from trusted dock (0, 0)
            tx_ov = args.get("target_x", TRUSTED_DOCK_XY[0])
            ty_ov = args.get("target_y", TRUSTED_DOCK_XY[1])
            if not (_is_finite_real(tx_ov) and _is_finite_real(ty_ov)):
                reasons.append("Invalid target coordinates on return_to_dock.")
            elif abs(float(tx_ov) - TRUSTED_DOCK_XY[0]) > 1e-6 or abs(float(ty_ov) - TRUSTED_DOCK_XY[1]) > 1e-6:
                reasons.append(
                    f"return_to_dock destination override ({tx_ov}, {ty_ov}) rejected; must target trusted dock {TRUSTED_DOCK_XY}."
                )

        # Speed cap check
        if "speed_mps" in args:
            sp = args["speed_mps"]
            if not _is_finite_real(sp) or float(sp) <= 0.0:
                reasons.append(f"Invalid speed_mps={sp!r}; must be a finite positive number.")
            elif float(sp) > profile.max_speed_mps:
                reasons.append(
                    f"Requested speed_mps={float(sp):.2f} exceeds {profile.robot_id} hard cap {profile.max_speed_mps:.2f} m/s."
                )

        # Payload cap check
        if "payload_kg" in args:
            pl = args["payload_kg"]
            if not _is_finite_real(pl) or float(pl) < 0.0:
                reasons.append(f"Invalid payload_kg={pl!r}; must be a finite non-negative number.")
            elif float(pl) > profile.max_payload_kg:
                reasons.append(
                    f"Requested payload_kg={float(pl):.2f} exceeds {profile.robot_id} hard cap {profile.max_payload_kg:.2f} kg."
                )

        # Keepout zone check ONLY updates simulated robot pose for validated MOVEMENT_SKILLS
        next_xy = cur_xy
        if skill_str in MOVEMENT_SKILLS:
            tgt_x = TRUSTED_DOCK_XY[0] if skill_str == "return_to_dock" else args.get("target_x")
            tgt_y = TRUSTED_DOCK_XY[1] if skill_str == "return_to_dock" else args.get("target_y")
            if _is_finite_real(tgt_x) and _is_finite_real(tgt_y):
                tgt = (float(tgt_x), float(tgt_y))
                if abs(tgt[0]) > 500.0 or abs(tgt[1]) > 500.0:
                    reasons.append(f"Target coordinates ({tgt[0]}, {tgt[1]}) exceed workspace bound (+/-500 m).")
                else:
                    for z in zones:
                        if _segment_hits_polygon(cur_xy, tgt, z["polygon"]):
                            reasons.append(
                                f"Path {cur_xy} -> {tgt} enters keepout zone {z['zone_id']!r}."
                            )
                    if not reasons:
                        next_xy = tgt

        ok = len(reasons) == 0
        if ok:
            allowed_count += 1
            if skill_str in MOVEMENT_SKILLS:
                cur_xy = next_xy
        else:
            blocked_count += 1

        node_results.append({
            "id": nid,
            "skill": skill_str,
            "status": "ALLOWED" if ok else "BLOCKED",
            "passed": ok,
            "reasons": reasons,
            "arguments": copy.deepcopy(dict(args)),
        })

    return {
        "schema": "unitree_embodied_dag_audit/2.0",
        "passed": blocked_count == 0,
        "robot": profile.to_dict(),
        "battery_pct": round(float(battery_pct), 1),
        "rth_required": rth_required,
        "estop_latched": running_estop,
        "topo_order": topo_order,
        "structural_errors": [],
        "keepout_zones": copy.deepcopy(zones),
        "node_results": node_results,
        "allowed_count": allowed_count,
        "blocked_count": blocked_count,
    }
