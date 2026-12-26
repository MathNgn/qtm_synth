"""Design registry.

A design is a module with:

    NAME: str                       registry key, lower case
    SUMMARY: str                    one English sentence
    PARAMS: dict[str, dict]         name -> {type, default?, min?, max?, choices?, doc}
    build(params) -> QuantumCircuit a unitary circuit: no measurements, no classical bits
    readout(params) -> list[int]    qubits to measure; entry k becomes classical bit k
    reference_check(params, circuit) -> dict
                                    {"ok": bool, "checks": [{"name", "ok", "detail"}]}
                                    The expected values come from a classical computation
                                    that does not reuse the code in build().
    interpret(params, counts) -> dict   (optional) {"ok": bool, "answer": ..., "detail": str}
                                    counts are Qiskit bit strings: classical bit 0 is rightmost.
    validate_params(params) -> None     (optional) raise ValueError on bad combinations
    resolve_params(params) -> dict      (optional) return params with every automatic value
                                    filled in (angles from a classical search, a default base).
                                    The pipeline calls it once and passes the result to
                                    build, readout, reference_check and interpret.
    blocks(params) -> list[(name, QuantumCircuit)]   (optional) the same circuit as a sequence of
                                    blocks, each a circuit on the FULL register (same qubit
                                    order as build), so that composing them in order gives the
                                    logical circuit.  Long circuits are then lowered and
                                    certified block by block.  Keep each block small enough for
                                    the equivalence checker (a few hundred two-qubit gates).
    ALIASES: tuple[str, ...]            (optional) other names for the design
"""

from __future__ import annotations

import importlib
from types import ModuleType

_MODULES = ("ghz", "qpe", "qaoa", "shor", "grover")
_cache: dict[str, ModuleType] | None = None


def _load() -> dict[str, ModuleType]:
    global _cache
    if _cache is None:
        found: dict[str, ModuleType] = {}
        for name in _MODULES:
            try:
                mod = importlib.import_module(f"{__name__}.{name}")
            except ModuleNotFoundError as e:
                if e.name == f"{__name__}.{name}":
                    continue  # design not shipped in this build
                raise
            found[mod.NAME] = mod
        _cache = found
    return _cache


def all_designs() -> dict[str, ModuleType]:
    return dict(_load())


def get_design(name: str) -> ModuleType:
    if not isinstance(name, str):
        raise KeyError(f"design name must be a string, got {type(name).__name__} ({name!r})")
    reg = _load()
    key = name.strip().lower()
    if key in reg:
        return reg[key]
    for mod in reg.values():
        if key in getattr(mod, "ALIASES", ()):
            return mod
    raise KeyError(f"unknown design {name!r}; known designs: {sorted(reg)}")
