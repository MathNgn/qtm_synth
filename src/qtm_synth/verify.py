"""Equivalence checking.  One rule: anything short of a positive verdict fails.

The engine is MQT QCEC, run in its sequential configuration.  The default
parallel portfolio returned "no information" now and then on small circuits in
our early test builds; the sequential configuration has not done so.  We do not
know the root cause, so we keep the rule strict instead of trusting the fix.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import asdict, dataclass, field
from importlib import metadata
from typing import Any

from qiskit import QuantumCircuit, qasm3

ENGINE = "mqt.qcec"
POSITIVE = ("equivalent", "equivalent_up_to_global_phase")

# Fixed checker configuration.  It is written into every certificate.
QCEC_CONFIG: dict[str, Any] = {
    "parallel": False,
    "run_alternating_checker": True,
    "run_simulation_checker": True,
    "run_construction_checker": False,
    "run_zx_checker": False,
}


def _version(pkg: str) -> str:
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return "not installed"


def tool_versions() -> dict[str, str]:
    import platform

    names = ("qtm_synth", "qiskit", "qiskit-aer", "mqt.qcec", "mqt.core", "numpy", "topospine", "pyzx", "mcp")
    out = {n: _version(n) for n in names}
    if out["topospine"] == "not installed":
        # TopoSpine is often used from a source checkout, which has no package metadata.
        try:
            import topospine

            out["topospine"] = f"{getattr(topospine, '__version__', 'unknown')} (source checkout)"
        except Exception:
            pass
    out["python"] = platform.python_version()
    return out


def circuit_sha256(circuit: QuantumCircuit) -> str:
    """Hash of the OpenQASM 3 text of a circuit."""
    return hashlib.sha256(qasm3.dumps(circuit).encode()).hexdigest()


def plain(circuit: QuantumCircuit) -> QuantumCircuit:
    """Copy onto one flat register, dropping layout, names and barriers."""
    out = QuantumCircuit(circuit.num_qubits)
    for inst in circuit.data:
        if inst.operation.name == "barrier":
            continue
        out.append(inst.operation, [circuit.find_bit(q).index for q in inst.qubits])
    out.global_phase = circuit.global_phase
    return out


@dataclass
class EquivalenceResult:
    ok: bool
    verdict: str
    engine: str = ENGINE
    engine_version: str = ""
    configuration: dict[str, Any] = field(default_factory=dict)
    seconds: float = 0.0
    checkers: list[dict[str, Any]] = field(default_factory=list)
    sha256_a: str = ""
    sha256_b: str = ""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def check_equivalence(a: QuantumCircuit, b: QuantumCircuit, *, timeout_s: float = 120.0) -> EquivalenceResult:
    """Do `a` and `b` implement the same unitary (up to global phase)?

    A positive verdict means equal up to a global phase.  That is the right
    notion for a whole circuit.  It is not enough for a block that will later
    be used under a control, where the phase becomes a relative phase; QCEC
    3.12 also does not read Qiskit's `global_phase` attribute.  The verdict
    string is kept so that a caller can be stricter.

    Both circuits must be measurement-free and have the same number of qubits.
    Wire k of `a` is compared with wire k of `b`; put any layout or output
    permutation into the circuits before calling (see lower.py).
    """
    base = dict(engine_version=_version("mqt.qcec"), configuration={**QCEC_CONFIG, "timeout": timeout_s})
    for c in (a, b):
        if c.num_clbits or any(i.operation.name in ("measure", "reset") for i in c.data):
            return EquivalenceResult(False, "rejected_input", error="circuits must be unitary: no measurement, no reset", **base)
        if c.parameters:
            return EquivalenceResult(False, "rejected_input", error="circuits must have no free parameters", **base)
    if a.num_qubits != b.num_qubits:
        return EquivalenceResult(False, "rejected_input", error=f"widths differ: {a.num_qubits} and {b.num_qubits}", **base)
    pa, pb = plain(a), plain(b)
    ha, hb = circuit_sha256(pa), circuit_sha256(pb)
    t0 = time.perf_counter()
    try:
        from mqt import qcec

        res = qcec.verify(pa, pb, timeout=timeout_s, **QCEC_CONFIG)
        verdict = res.equivalence.name
        detail = res.json()
        checkers = detail.get("checkers", []) if isinstance(detail, dict) else []
        err = None
    except Exception as e:  # a crash in the checker is a failed check
        verdict, checkers, err = "checker_error", [], f"{type(e).__name__}: {e}"
    return EquivalenceResult(
        ok=verdict in POSITIVE,
        verdict=verdict,
        seconds=round(time.perf_counter() - t0, 6),
        checkers=checkers,
        sha256_a=ha,
        sha256_b=hb,
        error=err,
        **base,
    )


def check_by_matrix(a: QuantumCircuit, b: QuantumCircuit, *, max_qubits: int = 10) -> dict[str, Any]:
    """Second, independent check for small circuits: compare the unitary matrices.

    This does not use QCEC at all.  It is exponential in the width, so it only
    runs up to `max_qubits`.
    """
    if a.num_qubits != b.num_qubits:
        return {"ran": True, "ok": False, "engine": "qiskit.quantum_info.Operator", "detail": "widths differ"}
    if a.num_qubits > max_qubits:
        return {"ran": False, "ok": None, "engine": "qiskit.quantum_info.Operator",
                "detail": f"skipped: {a.num_qubits} qubits is over the limit of {max_qubits}"}
    from qiskit.quantum_info import Operator

    import numpy as np

    ma, mb = Operator(plain(a)), Operator(plain(b))
    ok = bool(ma.equiv(mb))
    exact = bool(np.allclose(ma.data, mb.data, atol=1e-9))
    return {"ran": True, "ok": ok, "same_global_phase": exact, "engine": "qiskit.quantum_info.Operator",
            "detail": "unitary matrices compared up to global phase"}


def check_by_stimuli(a: QuantumCircuit, b: QuantumCircuit, *, count: int = 4, seed: int = 7,
                     max_qubits: int = 22, tol: float = 1e-7) -> dict[str, Any]:
    """Third check, for circuits too wide for a matrix: simulate both on the same inputs.

    Inputs are |0...0> and `count` random product states.  Agreement on a
    handful of inputs is evidence, not proof; disagreement on one is a proof of
    difference.  This uses the Aer statevector simulator, not QCEC.
    """
    engine = "qiskit-aer statevector, random product-state inputs"
    if count <= 0:
        return {"ran": False, "ok": None, "engine": engine, "detail": "not requested"}
    if a.num_qubits != b.num_qubits:
        return {"ran": True, "ok": False, "engine": engine, "detail": "widths differ"}
    n = a.num_qubits
    if n > max_qubits:
        return {"ran": False, "ok": None, "engine": engine,
                "detail": f"skipped: {n} qubits is over the limit of {max_qubits}"}
    import numpy as np
    from qiskit import transpile
    from qiskit_aer import AerSimulator

    rng = np.random.default_rng(seed)
    sim = AerSimulator(method="statevector", max_parallel_threads=1)
    worst = 1.0
    for k in range(count + 1):
        prep = QuantumCircuit(n)
        if k:
            for q in range(n):
                prep.u(*(rng.uniform(0, 2 * np.pi, 3)), q)
        states = []
        for c in (a, b):
            full = prep.compose(plain(c), range(n))
            full.save_statevector()
            full = transpile(full, sim, optimization_level=0)
            states.append(np.asarray(sim.run(full).result().get_statevector()))
        worst = min(worst, float(abs(np.vdot(states[0], states[1])) ** 2))
    ok = bool(worst > 1 - tol)
    return {"ran": True, "ok": ok, "engine": engine, "inputs": count + 1, "min_fidelity": worst,
            "detail": f"lowest output fidelity over {count + 1} inputs: {worst:.12f}"}
