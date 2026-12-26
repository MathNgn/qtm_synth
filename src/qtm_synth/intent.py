"""Typed design intent.

The intent is the only thing a language front end is allowed to write.  It is
a small JSON object: which design, with which parameters, for which target.
Everything after it is deterministic code.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

TARGETS = ("line", "grid", "heavy_hex", "full")


class IntentError(ValueError):
    """The intent names an unknown design or carries a bad parameter."""


@dataclass(frozen=True)
class Intent:
    design: str
    params: dict[str, Any] = field(default_factory=dict)
    target: str = "line"
    opt_level: int = 2
    shots: int = 2000
    seed: int = 7
    source_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Intent":
        allowed = {"design", "params", "target", "opt_level", "shots", "seed", "source_text"}
        extra = set(d) - allowed
        if extra:
            raise IntentError(f"unknown intent fields: {sorted(extra)}")
        if "design" not in d:
            raise IntentError("intent has no 'design'")
        return validate(cls(**d))

    @classmethod
    def from_json(cls, text: str) -> "Intent":
        try:
            d = json.loads(text)
        except json.JSONDecodeError as e:
            raise IntentError(f"intent is not JSON: {e}") from e
        if not isinstance(d, dict):
            raise IntentError("intent must be a JSON object")
        return cls.from_dict(d)


def _check_param(name: str, spec: dict[str, Any], value: Any) -> Any:
    kind = spec.get("type", "int")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise IntentError(f"parameter {name!r} must be an integer, got {value!r}")
    elif kind == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise IntentError(f"parameter {name!r} must be a number, got {value!r}")
        value = float(value)
    elif kind == "str":
        if not isinstance(value, str):
            raise IntentError(f"parameter {name!r} must be a string, got {value!r}")
    elif kind == "bool":
        if not isinstance(value, bool):
            raise IntentError(f"parameter {name!r} must be true or false, got {value!r}")
    elif kind == "list":
        if not isinstance(value, (list, tuple)):
            raise IntentError(f"parameter {name!r} must be a list, got {value!r}")
        value = list(value)
    if kind in ("int", "float"):
        if "min" in spec and value < spec["min"]:
            raise IntentError(f"parameter {name!r}={value} is below the minimum {spec['min']}")
        if "max" in spec and value > spec["max"]:
            raise IntentError(f"parameter {name!r}={value} is above the maximum {spec['max']}")
    if "choices" in spec and value not in spec["choices"]:
        raise IntentError(f"parameter {name!r}={value!r} is not one of {spec['choices']}")
    return value


def validate(intent: Intent) -> Intent:
    """Return a copy with defaults filled in, or raise IntentError."""
    from .designs import get_design

    if not isinstance(intent.design, str) or not intent.design.strip():
        raise IntentError(f"design must be a non-empty string, got {intent.design!r}")
    try:
        mod = get_design(intent.design)
    except KeyError as e:
        raise IntentError(str(e)) from e
    if not isinstance(intent.target, str) or intent.target not in TARGETS:
        raise IntentError(f"unknown target {intent.target!r}; choose one of {TARGETS}")
    if isinstance(intent.opt_level, bool) or not isinstance(intent.opt_level, int) or intent.opt_level not in (0, 1, 2, 3):
        raise IntentError(f"opt_level must be an integer 0, 1, 2 or 3, got {intent.opt_level!r}")
    if isinstance(intent.shots, bool) or not isinstance(intent.shots, int) or not 1 <= intent.shots <= 1_000_000:
        raise IntentError(f"shots must be an integer between 1 and 1000000, got {intent.shots!r}")
    if isinstance(intent.seed, bool) or not isinstance(intent.seed, int) or intent.seed < 0:
        raise IntentError(f"seed must be a non-negative integer, got {intent.seed!r}")
    if intent.source_text is not None and not isinstance(intent.source_text, str):
        raise IntentError(f"source_text must be a string or null, got {intent.source_text!r}")
    if not isinstance(intent.params, dict):
        raise IntentError("params must be an object")
    specs: dict[str, dict[str, Any]] = mod.PARAMS
    unknown = set(intent.params) - set(specs)
    if unknown:
        raise IntentError(
            f"design {intent.design!r} has no parameters {sorted(unknown)}; it takes {sorted(specs)}"
        )
    params: dict[str, Any] = {}
    for name, spec in specs.items():
        if name in intent.params:
            params[name] = _check_param(name, spec, intent.params[name])
        elif "default" in spec:
            params[name] = spec["default"]
        else:
            raise IntentError(f"design {intent.design!r} needs parameter {name!r}: {spec.get('doc', '')}")
    check = getattr(mod, "validate_params", None)
    if check is not None:
        try:
            check(params)
        except ValueError as e:
            raise IntentError(str(e)) from e
    return Intent(
        design=mod.NAME,
        params=params,
        target=intent.target,
        opt_level=intent.opt_level,
        shots=intent.shots,
        seed=intent.seed,
        source_text=intent.source_text,
    )
