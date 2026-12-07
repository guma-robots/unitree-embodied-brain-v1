"""Pure-stdlib typed skill registry for the v1.0 single-robot educational architecture."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

SKILL_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
ALLOWED_PARAM_TYPES = ("string", "number", "integer", "boolean")
ALLOWED_CATEGORIES = ("read_only", "motion", "safety_stop")


def _is_finite_real(val: Any) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    try:
        return math.isfinite(float(val))
    except (OverflowError, ValueError, TypeError):
        return False


@dataclass(frozen=True)
class SkillParam:
    name: str
    param_type: str
    description: str
    required: bool = True
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    enum: Optional[Tuple[Any, ...]] = None

    def validate_definition(self) -> None:
        if not isinstance(self.name, str) or not SKILL_NAME_RE.match(self.name):
            raise ValueError(f"Invalid parameter name: {self.name!r}")
        if self.param_type not in ALLOWED_PARAM_TYPES:
            raise ValueError(f"Unsupported param_type {self.param_type!r}; expected one of {ALLOWED_PARAM_TYPES}")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError(f"Parameter {self.name!r} requires a non-empty description")
        if not isinstance(self.required, bool):
            raise ValueError(f"Parameter {self.name!r} 'required' must be boolean")
        if self.min_value is not None and not _is_finite_real(self.min_value):
            raise ValueError(f"Parameter {self.name!r} min_value must be finite")
        if self.max_value is not None and not _is_finite_real(self.max_value):
            raise ValueError(f"Parameter {self.name!r} max_value must be finite")
        if self.min_value is not None and self.max_value is not None and float(self.min_value) > float(self.max_value):
            raise ValueError(f"Parameter {self.name!r} min_value exceeds max_value")

    def validate_argument(self, value: Any) -> List[str]:
        errs: List[str] = []
        if self.param_type == "boolean":
            if not isinstance(value, bool):
                errs.append(f"param '{self.name}' must be strict boolean, got {type(value).__name__}")
                return errs
        elif self.param_type == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                errs.append(f"param '{self.name}' must be strict integer, got {type(value).__name__}")
                return errs
        elif self.param_type == "number":
            if not _is_finite_real(value):
                errs.append(f"param '{self.name}' must be a finite number, got {value!r}")
                return errs
        elif self.param_type == "string":
            if not isinstance(value, str) or not value.strip():
                errs.append(f"param '{self.name}' must be a non-empty string")
                return errs

        if self.param_type in ("number", "integer"):
            fval = float(value)
            if self.min_value is not None and fval < float(self.min_value):
                errs.append(f"param '{self.name}'={fval} below min_value {self.min_value}")
            if self.max_value is not None and fval > float(self.max_value):
                errs.append(f"param '{self.name}'={fval} above max_value {self.max_value}")
        if self.enum is not None and value not in self.enum:
            errs.append(f"param '{self.name}'={value!r} not in allowed enum {list(self.enum)}")
        return errs


@dataclass(frozen=True)
class SkillSpec:
    name: str
    description: str
    category: str
    params: Tuple[SkillParam, ...] = field(default_factory=tuple)

    def validate_definition(self) -> None:
        if not isinstance(self.name, str) or not SKILL_NAME_RE.match(self.name):
            raise ValueError(f"Invalid skill name: {self.name!r}")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError(f"Skill {self.name!r} requires a non-empty description")
        if self.category not in ALLOWED_CATEGORIES:
            raise ValueError(f"Skill {self.name!r} invalid category {self.category!r}; expected one of {ALLOWED_CATEGORIES}")
        seen: set[str] = set()
        for p in self.params:
            p.validate_definition()
            if p.name in seen:
                raise ValueError(f"Duplicate parameter {p.name!r} in skill {self.name!r}")
            seen.add(p.name)


class SkillRegistry:
    """Deterministic registry enforcing unique skill IDs and strict argument validation."""

    def __init__(self) -> None:
        self._skills: Dict[str, SkillSpec] = {}

    def register(self, spec: SkillSpec) -> None:
        spec.validate_definition()
        if spec.name in self._skills:
            raise ValueError(f"Duplicate skill registration: {spec.name!r}")
        self._skills[spec.name] = spec

    def get(self, name: Any) -> Optional[SkillSpec]:
        if not isinstance(name, str):
            return None
        return self._skills.get(name)

    def list_skills(self) -> List[SkillSpec]:
        return [self._skills[k] for k in sorted(self._skills)]

    def validate_call(self, skill_name: Any, arguments: Any) -> List[str]:
        if not isinstance(skill_name, str) or skill_name not in self._skills:
            return [f"Unknown or invalid skill name: {skill_name!r}"]
        if not isinstance(arguments, dict):
            return [f"Arguments for skill {skill_name!r} must be a JSON object, got {type(arguments).__name__}"]
        spec = self._skills[skill_name]
        errors: List[str] = []
        param_map = {p.name: p for p in spec.params}
        for key in arguments:
            if not isinstance(key, str) or key not in param_map:
                errors.append(f"Unexpected argument {key!r} for skill {skill_name!r}")
        for p in spec.params:
            if p.name not in arguments:
                if p.required:
                    errors.append(f"Missing required parameter {p.name!r} for skill {skill_name!r}")
            else:
                errors.extend(p.validate_argument(arguments[p.name]))
        return errors


def load_registry_from_dict(doc: Any) -> SkillRegistry:
    if not isinstance(doc, dict):
        raise ValueError("Skill catalog root must be a JSON object")
    if doc.get("schema") != "guma_brain_v1_skills/1.0":
        raise ValueError(f"Unsupported skills schema: {doc.get('schema')!r}")
    skills_raw = doc.get("skills")
    if not isinstance(skills_raw, list) or not skills_raw:
        raise ValueError("'skills' must be a non-empty list")
    reg = SkillRegistry()
    for idx, entry in enumerate(skills_raw):
        if not isinstance(entry, dict):
            raise ValueError(f"skills[{idx}] must be an object")
        raw_params = entry.get("params", [])
        if not isinstance(raw_params, list):
            raise ValueError(f"skills[{idx}].params must be a list")
        params: List[SkillParam] = []
        for p_idx, p in enumerate(raw_params):
            if not isinstance(p, dict):
                raise ValueError(f"skills[{idx}].params[{p_idx}] must be an object")
            enum_raw = p.get("enum")
            if enum_raw is not None and not isinstance(enum_raw, list):
                raise ValueError(f"skills[{idx}].params[{p_idx}].enum must be a list")
            params.append(
                SkillParam(
                    name=p.get("name", ""),
                    param_type=p.get("type", ""),
                    description=p.get("description", ""),
                    required=p.get("required", True),
                    min_value=p.get("min_value"),
                    max_value=p.get("max_value"),
                    enum=tuple(enum_raw) if enum_raw is not None else None,
                )
            )
        reg.register(
            SkillSpec(
                name=entry.get("name", ""),
                description=entry.get("description", ""),
                category=entry.get("category", ""),
                params=tuple(params),
            )
        )
    return reg
