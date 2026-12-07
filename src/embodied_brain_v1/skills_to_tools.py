"""Export SkillRegistry definitions to deterministic JSON Schema tool specifications."""

from __future__ import annotations

from typing import Any, Dict, List

from .skills_registry import SkillRegistry


def export_tools_json_schema(registry: SkillRegistry) -> Dict[str, Any]:
    """Convert registered v1.0 skills into provider-agnostic JSON Schema tool definitions."""
    tools: List[Dict[str, Any]] = []
    for spec in registry.list_skills():
        props: Dict[str, Any] = {}
        required: List[str] = []
        for p in spec.params:
            prop: Dict[str, Any] = {
                "type": p.param_type,
                "description": p.description,
            }
            if p.min_value is not None:
                prop["minimum"] = p.min_value
            if p.max_value is not None:
                prop["maximum"] = p.max_value
            if p.enum is not None:
                prop["enum"] = list(p.enum)
            props[p.name] = prop
            if p.required:
                required.append(p.name)
        tools.append({
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "x-safety-category": spec.category,
                "parameters": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": props,
                    "required": required,
                },
            },
        })
    return {
        "schema": "guma_brain_v1_tools/1.0.0",
        "tool_count": len(tools),
        "tools": tools,
    }
