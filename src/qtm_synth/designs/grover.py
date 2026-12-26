"""Grover search with an optimized, checked phase oracle."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector

NAME = "grover"
ALIASES = ("grover search", "amplitude amplification", "quantum search", "search")
SUMMARY = "Grover search over n qubits for the marked basis states, with a minimized phase oracle."
_ORACLES = ("auto", "minterm", "dsop", "sop_ie", "pprm", "fprm", "esop", "diagonal", "cover")
PARAMS = {
    "n": {"type": "int", "default": 3, "min": 2, "max": 8, "doc": "number of search qubits"},
    "marked": {"type": "list", "default": [],
               "doc": "marked states: Qiskit bit strings (rightmost character = qubit 0) or "
                      "integers; empty means the all-ones state"},
    "iterations": {"type": "int", "default": -1, "min": -1, "max": 64,
                   "doc": "Grover iterations; -1 means the integer that maximizes success"},
    "oracle": {"type": "str", "default": "auto", "choices": list(_ORACLES),
               "doc": "oracle construction; auto picks the cheapest verified one "
                      "('cover' means the disjoint minimized cover, dsop)"},
}


def _marked(params: dict) -> list[int]:
    n = params["n"]
    m = params.get("marked")
    if not m:
        return [(1 << n) - 1]
    out: set[int] = set()
    for v in m:
        if isinstance(v, str):
            s = v.strip()
            if len(s) != n or set(s) - {"0", "1"}:
                raise ValueError(f"marked state {v!r} must be a {n}-character bit string")
            out.add(int(s, 2))
        elif isinstance(v, int) and not isinstance(v, bool) and 0 <= v < (1 << n):
            out.add(v)
        else:
            raise ValueError(f"marked state {v!r} is not a bit string or an integer below {1 << n}")
    return sorted(out)


def _theta(params: dict) -> float:
    return math.asin(math.sqrt(len(_marked(params)) / (1 << params["n"])))


def optimal_iterations(n: int, n_marked: int) -> int:
    """Integer k maximizing sin^2((2k+1) theta), sin theta = sqrt(M/N)."""
    th = math.asin(math.sqrt(n_marked / (1 << n)))
    ks = range(0, int(math.ceil(math.pi / (4 * th))) + 1)
    return max(ks, key=lambda k: (round(math.sin((2 * k + 1) * th) ** 2, 12), -k))


def _iterations(params: dict) -> int:
    k = params.get("iterations")
    if k is None or int(k) < 0:
        return optimal_iterations(params["n"], len(_marked(params)))
    return int(k)


def validate_params(params: dict) -> None:
    n = params["n"]
    m = _marked(params)
    if not m:
        raise ValueError("Grover search needs at least one marked state")
    if len(m) >= (1 << n):
        raise ValueError("every state is marked; there is nothing to search for")
    # Canonicalize sentinels to concrete values so a validated intent re-validates
    # unchanged and shows the user what will actually run.
    params["marked"] = [format(x, f"0{n}b") for x in m]
    params["iterations"] = _iterations(params)


def _oracle(params: dict) -> tuple[QuantumCircuit, dict[str, Any]]:
    from ..optimize.oracle import phase_oracle

    method = params.get("oracle", "auto")
    method = "dsop" if method == "cover" else method
    return phase_oracle(_marked(params), params["n"], method=method,
                        check=params["n"] <= 6)


def build(params: dict) -> QuantumCircuit:
    params = dict(params)
    validate_params(params)
    n = params["n"]
    q = QuantumRegister(n, "q")
    c = QuantumCircuit(q, name=f"grover_{n}")
    oracle, rep = _oracle(params)
    diff = QuantumCircuit(n, name="diffusion")
    diff.h(range(n))
    diff.x(range(n))
    diff.h(n - 1)
    diff.mcx(list(range(n - 1)), n - 1)
    diff.h(n - 1)
    diff.x(range(n))
    diff.h(range(n))
    c.h(q)
    for _ in range(_iterations(params)):
        c.compose(oracle, q, inplace=True)
        c.compose(diff, q, inplace=True)
    c.metadata = {"oracle_method": rep["method"], "oracle_two_qubit": rep["two_qubit"],
                  "oracle_baseline_two_qubit": rep["baseline_two_qubit"],
                  "oracle_checked": rep["ok"], "iterations": _iterations(params)}
    return c


def readout(params: dict) -> list[int]:
    return list(range(params["n"]))


def reference_check(params: dict, circuit: QuantumCircuit) -> dict:
    """Closed-form amplitude amplification (numpy) vs the circuit's statevector."""
    n = params["n"]
    marked = _marked(params)
    N, M = 1 << n, len(marked)
    k = _iterations(params)
    th = math.asin(math.sqrt(M / N))
    a_m = math.sin((2 * k + 1) * th) / math.sqrt(M)
    a_u = math.cos((2 * k + 1) * th) / math.sqrt(N - M)
    mask = np.zeros(N, dtype=bool)
    mask[marked] = True
    want = np.where(mask, a_m, a_u).astype(complex)
    got = Statevector.from_instruction(circuit).data
    overlap = abs(np.vdot(want, got))
    p = np.abs(got) ** 2
    p_succ, p_theory = float(p[mask].sum()), math.sin((2 * k + 1) * th) ** 2
    top_ok = bool(p[mask].min() >= p[~mask].max() - 1e-9)
    checks = [
        {"name": "statevector equals the closed-form Grover state (up to global phase)",
         "ok": bool(abs(overlap - 1) < 1e-8), "detail": f"|overlap| = {overlap:.12f}"},
        {"name": "success probability equals sin^2((2k+1)theta)",
         "ok": bool(abs(p_succ - p_theory) < 1e-8),
         "detail": f"circuit {p_succ:.10f}, formula {p_theory:.10f}, k = {k}, M = {M}, N = {N}"},
        {"name": "marked states are the most probable",
         "ok": top_ok, "detail": f"min marked {p[mask].min():.6f}, max unmarked {p[~mask].max():.6f}"},
    ]
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def interpret(params: dict, counts: dict[str, int]) -> dict:
    n = params["n"]
    marked = {format(m, f"0{n}b") for m in _marked(params)}
    total = sum(counts.values()) or 1
    hits = sum(v for key, v in counts.items() if key.replace(" ", "") in marked)
    k = _iterations(params)
    p_theory = math.sin((2 * k + 1) * _theta(params)) ** 2
    sigma = math.sqrt(max(p_theory * (1 - p_theory), 1e-12) / total)
    top = sorted(counts.items(), key=lambda kv: -kv[1])[: max(len(marked), 1)]
    ok = abs(hits / total - p_theory) <= 5 * sigma + 1e-9
    return {
        "ok": bool(ok),
        "answer": {"found": [s for s, _ in top], "marked": sorted(marked),
                   "success_fraction": hits / total, "theory": p_theory},
        "detail": f"{hits}/{total} shots on marked states; theory {p_theory:.4f} "
                  f"(pass band 5 sigma = {5 * sigma:.4f})",
    }
