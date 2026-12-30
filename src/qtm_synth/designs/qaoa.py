"""QAOA for unweighted MaxCut.

Bit order convention:
    The circuit uses a single named ``QuantumRegister(n, "v")`` where qubit
    ``v[i]`` represents vertex ``i`` of the graph.  ``readout(params)`` returns
    ``[0, 1, ..., n - 1]`` so vertex ``i`` maps to classical bit ``i``.  In
    Qiskit measurement bit strings (classical bit 0 rightmost), vertex ``i`` has
    assignment ``(int(bitstring, 2) >> i) & 1``.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector
from scipy.linalg import expm
from scipy.optimize import minimize

NAME = "qaoa"
ALIASES = (
    "maxcut",
    "max-cut",
    "max_cut",
    "max cut",
    "qaoa maxcut",
    "qaoa-maxcut",
)
SUMMARY = "Approximate MaxCut on an unweighted graph using a p-layer QAOA circuit."

PARAMS: dict[str, dict[str, Any]] = {
    "graph": {
        "type": "str",
        "default": "ring",
        "choices": ["ring", "path", "complete", "star", "custom"],
        "doc": "graph family ('ring', 'path', 'complete', 'star', or 'custom' with 'edges')",
    },
    "edges": {
        "type": "list",
        "default": [],
        "doc": "optional list of [i, j] undirected edges (required when graph='custom')",
    },
    "n": {
        "type": "int",
        "default": 4,
        "min": 2,
        "max": 10,
        "doc": "number of vertices (qubits)",
    },
    "p": {
        "type": "int",
        "default": 1,
        "min": 1,
        "max": 3,
        "doc": "number of QAOA layers",
    },
    "gammas": {
        "type": "list",
        "default": [],
        "doc": "optional list of p cost-layer angles in radians (auto-optimised if empty)",
    },
    "betas": {
        "type": "list",
        "default": [],
        "doc": "optional list of p mixer-layer angles in radians (auto-optimised if empty)",
    },
}

_PAULI_X = np.array([[0.0, 1.0], [1.0, 0.0]], dtype=complex)
_ANGLE_CACHE: dict[tuple[int, tuple[tuple[int, int], ...], int], tuple[list[float], list[float]]] = {}


def _canonical_edges(raw_edges: list[Any], n: int) -> list[tuple[int, int]]:
    """Validate and normalize an explicit edge list."""
    seen: set[tuple[int, int]] = set()
    out: list[tuple[int, int]] = []
    for idx, pair in enumerate(raw_edges):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(
                f"edge at index {idx} must be a two-element [u, v] pair, got {pair!r}"
            )
        u, v = pair
        if isinstance(u, bool) or not isinstance(u, int) or isinstance(v, bool) or not isinstance(v, int):
            raise ValueError(f"edge {pair!r} must contain integer vertex indices")
        if not (0 <= u < n and 0 <= v < n):
            raise ValueError(f"edge {pair!r} has vertex index out of range 0..{n - 1}")
        if u == v:
            raise ValueError(f"self-loop edge {pair!r} is not allowed in MaxCut")
        key = (min(u, v), max(u, v))
        if key in seen:
            raise ValueError(f"duplicate undirected edge {pair!r}")
        seen.add(key)
        out.append(key)
    return out


def graph_edges(params: dict[str, Any]) -> list[tuple[int, int]]:
    """Return the undirected edge list for params."""
    n = int(params["n"])
    raw_edges = params.get("edges") or []
    if raw_edges:
        return _canonical_edges(raw_edges, n)

    graph = params["graph"]
    if graph == "ring":
        if n < 3:
            raise ValueError("ring graph requires at least 3 vertices (n >= 3)")
        return [(i, (i + 1) % n) for i in range(n)]
    if graph == "path":
        return [(i, i + 1) for i in range(n - 1)]
    if graph == "complete":
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    if graph == "star":
        return [(0, i) for i in range(1, n)]
    if graph == "custom":
        raise ValueError("graph='custom' requires a non-empty 'edges' list of [i, j] pairs")
    raise ValueError(f"unknown graph family {graph!r}")


def validate_params(params: dict[str, Any]) -> None:
    """Validate parameter values and combinations."""
    n = params["n"]
    p = params["p"]
    gammas = params["gammas"]
    betas = params["betas"]

    # Validate graph / edge list.
    edges = graph_edges(params)
    if not edges:
        raise ValueError("graph must have at least one edge")

    # Validate gammas / betas.
    if bool(gammas) != bool(betas):
        raise ValueError(
            "provide both 'gammas' and 'betas', or leave both empty to optimise angles automatically"
        )
    if gammas:
        if len(gammas) != p or len(betas) != p:
            raise ValueError(
                f"'gammas' (len {len(gammas)}) and 'betas' (len {len(betas)}) "
                f"must each have length p={p}"
            )
        for name, arr in (("gammas", gammas), ("betas", betas)):
            for val in arr:
                if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                    raise ValueError(f"all entries of {name!r} must be finite numbers, got {val!r}")
    if n < 2 or n > 10:
        raise ValueError(f"parameter 'n' must be between 2 and 10, got {n!r}")
    if p < 1 or p > 3:
        raise ValueError(f"parameter 'p' must be between 1 and 3, got {p!r}")


def _cost_diagonal(n: int, edges: list[tuple[int, int]]) -> np.ndarray:
    """Brute-force MaxCut value C(z) for every z in 0 .. 2^n - 1 (vertex i = bit i)."""
    states = np.arange(1 << n, dtype=np.uint32)
    diag = np.zeros(1 << n, dtype=np.float64)
    for u, v in edges:
        diag += (((states >> u) & 1) != ((states >> v) & 1)).astype(np.float64)
    return diag


def _simulate_qaoa_numpy(
    n: int,
    c_diag: np.ndarray,
    gammas: list[float] | np.ndarray,
    betas: list[float] | np.ndarray,
) -> np.ndarray:
    """Independent numpy statevector simulation of QAOA using explicit mixer matrix exponentials.

    Note: Qiskit orders qubit 0 as the least-significant bit of the flat
    statevector index.  When reshaped as ``(2,) * n``, axis ``n - 1 - q``
    corresponds to qubit ``q``.  Since the mixer ``exp(-i * beta * sum_q X_q)``
    applies the same single-qubit matrix ``expm(-1j * beta * X)`` to every
    qubit, applying it along each axis ``0 .. n - 1`` is exact.
    """
    psi = np.full(1 << n, 1.0 / math.sqrt(1 << n), dtype=complex)
    for gamma, beta in zip(gammas, betas):
        # Cost unitary: exp(-i * gamma * C)
        psi = np.exp(-1j * float(gamma) * c_diag) * psi
        # Mixer unitary: tensor product of exp(-i * beta * X) on every qubit
        u_mix = expm(-1j * float(beta) * _PAULI_X)
        tensor = psi.reshape((2,) * n)
        for axis in range(n):
            tensor = np.tensordot(u_mix, tensor, axes=([1], [axis]))
            tensor = np.moveaxis(tensor, 0, axis)
        psi = tensor.reshape(-1)
    return psi


def resolve_angles(params: dict[str, Any]) -> tuple[list[float], list[float]]:
    """Return (gammas, betas) for params, optimising deterministically if omitted.

    Exposed as a public helper so the pipeline can record the resolved angles.
    """
    gammas = params.get("gammas") or []
    betas = params.get("betas") or []
    if gammas and betas:
        return ([float(x) for x in gammas], [float(x) for x in betas])

    n = int(params["n"])
    p = int(params["p"])
    edges = graph_edges(params)
    cache_key = (n, tuple(edges), p)
    if cache_key in _ANGLE_CACHE:
        g_cached, b_cached = _ANGLE_CACHE[cache_key]
        return (list(g_cached), list(b_cached))

    c_diag = _cost_diagonal(n, edges)

    def neg_expectation(x: np.ndarray) -> float:
        psi = _simulate_qaoa_numpy(n, c_diag, x[:p], x[p:])
        probs = np.abs(psi) ** 2
        return -float(np.dot(probs, c_diag))

    best_val = float("inf")
    best_x: np.ndarray | None = None

    if p == 1:
        # Deterministic coarse grid search followed by Nelder-Mead polish.
        g_grid = np.linspace(0.1, math.pi - 0.1, 15)
        b_grid = np.linspace(0.05, 0.5 * math.pi - 0.05, 11)
        for g in g_grid:
            for b in b_grid:
                x0 = np.array([g, b], dtype=float)
                val = neg_expectation(x0)
                if val < best_val:
                    best_val = val
                    best_x = x0
        res = minimize(
            neg_expectation,
            best_x,
            method="Nelder-Mead",
            options={"xatol": 1e-4, "fatol": 1e-5, "maxiter": 200},
        )
        if res.fun < best_val:
            best_val = float(res.fun)
            best_x = res.x
    else:
        # Deterministic multi-start with a fixed seed.
        rng = np.random.default_rng(7)
        ramp_g = np.linspace(0.3, 1.2, p)
        ramp_b = np.linspace(0.6, 0.2, p)
        starts = [np.concatenate([ramp_g, ramp_b])]
        for _ in range(5):
            g0 = rng.uniform(0.1, math.pi - 0.1, size=p)
            b0 = rng.uniform(0.05, 0.5 * math.pi - 0.05, size=p)
            starts.append(np.concatenate([g0, b0]))
        for x0 in starts:
            res = minimize(
                neg_expectation,
                x0,
                method="Nelder-Mead",
                options={"xatol": 1e-3, "fatol": 1e-4, "maxiter": 250},
            )
            if res.fun < best_val:
                best_val = float(res.fun)
                best_x = res.x

    assert best_x is not None
    opt_g = [float(v) for v in best_x[:p]]
    opt_b = [float(v) for v in best_x[p:]]
    _ANGLE_CACHE[cache_key] = (opt_g, opt_b)
    return (list(opt_g), list(opt_b))


def resolve_params(params: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of params with automatically optimised gammas/betas filled in.

    Called once by the pipeline so the chosen angles are recorded in the
    certificate and reused directly by build/reference_check without re-searching.
    """
    gammas, betas = resolve_angles(params)
    out = dict(params)
    out["gammas"] = gammas
    out["betas"] = betas
    return out


def build(params: dict[str, Any]) -> QuantumCircuit:
    """Build the unitary p-layer QAOA MaxCut circuit (no measurements or classical bits)."""
    n = int(params["n"])
    p = int(params["p"])
    edges = graph_edges(params)
    gammas, betas = resolve_angles(params)

    verts = QuantumRegister(n, "v")
    graph_label = "custom" if (params.get("edges") or []) else params["graph"]
    qc = QuantumCircuit(verts, name=f"qaoa_{graph_label}_{n}_p{p}")

    # Initial uniform superposition |+>^{\otimes n}.
    for q in range(n):
        qc.h(verts[q])

    # Alternating cost and mixer layers.
    # Cost: exp(-i * gamma * sum (1 - Z_u Z_v)/2) ~ prod exp(+i * (gamma/2) * Z_u Z_v) = prod RZZ(-gamma).
    # Mixer: exp(-i * beta * sum X_q) = prod RX(2 * beta).
    for gamma, beta in zip(gammas, betas):
        for u, v in edges:
            qc.rzz(-gamma, verts[u], verts[v])
        for q in range(n):
            qc.rx(2.0 * beta, verts[q])

    return qc


def readout(params: dict[str, Any]) -> list[int]:
    """Return all vertex qubit indices [0, 1, ..., n-1]."""
    return list(range(int(params["n"])))


def reference_check(params: dict[str, Any], circuit: QuantumCircuit) -> dict[str, Any]:
    """Verify QAOA circuit against an independent numpy statevector and brute-force MaxCut."""
    n = int(params["n"])
    edges = graph_edges(params)
    gammas, betas = resolve_angles(params)

    if circuit.num_qubits != n:
        return {
            "ok": False,
            "checks": [
                {
                    "name": "circuit width matches n",
                    "ok": False,
                    "detail": f"expected {n} qubits, got {circuit.num_qubits}",
                }
            ],
        }

    c_diag = _cost_diagonal(n, edges)
    c_max = float(np.max(c_diag))
    random_cut = 0.5 * len(edges)
    random_ratio = random_cut / c_max

    # Independent numpy reference (does not reuse build()).
    ref_psi = _simulate_qaoa_numpy(n, c_diag, gammas, betas)
    ref_probs = np.abs(ref_psi) ** 2
    ref_exp = float(np.dot(ref_probs, c_diag))

    # Circuit statevector expectation and full complex state comparison.
    got_psi = Statevector.from_instruction(circuit).data
    got_probs = np.abs(got_psi) ** 2
    got_exp = float(np.dot(got_probs, c_diag))

    overlap = complex(np.vdot(ref_psi, got_psi))
    abs_overlap = abs(overlap)
    infidelity = max(0.0, 1.0 - abs_overlap)
    phase = overlap / abs_overlap if abs_overlap > 0.0 else 1.0
    max_amp_err = float(np.max(np.abs(got_psi - phase * ref_psi)))
    state_ok = bool(infidelity < 1e-9 and max_amp_err < 1e-9)

    exp_err = abs(got_exp - ref_exp)
    prob_err = float(np.max(np.abs(got_probs - ref_probs)))
    exp_ok = bool(exp_err < 1e-9 and prob_err < 1e-9)

    approx_ratio = got_exp / c_max
    ratio_ok = bool(approx_ratio > random_ratio + 1e-9)

    checks = [
        {
            "name": "full output statevector matches independent numpy reference up to global phase",
            "ok": state_ok,
            "detail": (
                f"1 - |overlap| = {infidelity:.3e}, max |amp_got - e^(i*g)*amp_ref| = {max_amp_err:.3e} (tol 1e-9)"
            ),
        },
        {
            "name": "expected cut <C> and measurement distribution match independent numpy reference",
            "ok": exp_ok,
            "detail": (
                f"<C>_circuit = {got_exp:.9f}, <C>_ref = {ref_exp:.9f}, "
                f"|<C> diff| = {exp_err:.3e}, max |p diff| = {prob_err:.3e} (tol 1e-9)"
            ),
        },
    ]
    quality = {
        "ran": True, "ok": ratio_ok, "expected_cut": got_exp, "random_cut": random_cut,
        "max_cut": int(c_max), "ratio": approx_ratio, "random_ratio": random_ratio,
        "detail": (f"expected cut {got_exp:.6f} vs random {random_cut:.6f} "
                   f"(maximum {int(c_max)}; ratio must beat random by > 1e-9)"),
    }
    return {"ok": state_ok and exp_ok, "checks": checks, "quality_check": quality}


def interpret(params: dict[str, Any], counts: dict[str, int]) -> dict[str, Any]:
    """Interpret Qiskit measurement counts as MaxCut solutions."""
    n = int(params["n"])
    edges = graph_edges(params)
    c_diag = _cost_diagonal(n, edges)
    c_max = int(np.max(c_diag))

    if not counts:
        return {
            "ok": False,
            "answer": {
                "best_cut": None,
                "best_bitstring": None,
                "mean_cut": None,
                "max_cut": c_max,
                "optimum_sampled": False,
            },
            "detail": "no measurement counts provided",
        }

    total = sum(counts.values())
    best_cut = -1
    best_bits = ""
    weighted_sum = 0.0
    for bits, cnt in counts.items():
        z = int(bits, 2)
        cut = int(c_diag[z])
        weighted_sum += cut * cnt
        if cut > best_cut or (cut == best_cut and cnt > counts.get(best_bits, -1)):
            best_cut = cut
            best_bits = bits

    mean_cut = weighted_sum / total
    optimum_sampled = bool(best_cut == c_max)

    return {
        "ok": optimum_sampled,
        "answer": {
            "best_cut": best_cut,
            "best_bitstring": best_bits,
            "mean_cut": mean_cut,
            "max_cut": c_max,
            "optimum_sampled": optimum_sampled,
        },
        "detail": (
            f"best cut {best_cut}/{c_max} (bitstring {best_bits}), "
            f"mean cut {mean_cut:.4f} over {total} shots, "
            f"optimum_sampled={optimum_sampled}"
        ),
    }
