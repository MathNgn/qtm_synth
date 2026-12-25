"""qtm_synth spike: textbook Shor order-finding, intent -> build -> lower -> verify -> simulate -> emit.

Backends for controlled modular multiplication |x> -> |b*x mod N>:
  explicit    : hand-written SWAP/X networks, N=15 only (textbook; Clifford+T exact).
  qrisp       : Qrisp QuantumModulus in-place multiplication (Montgomery), any odd N (scalable).
  permutation : dense permutation UnitaryGate, any N. NON-SCALABLE fallback (O(4^n) synthesis).
"""
from __future__ import annotations

import json
import math
import time
from fractions import Fraction

from qiskit import QuantumCircuit, qasm3, transpile
from qiskit.circuit.library import QFTGate, UnitaryGate
from qiskit.transpiler import CouplingMap

BASIS = ["cx", "rz", "sx", "x"]
CLIFFORD_T = ["cx", "h", "s", "sdg", "t", "tdg", "x", "z"]
REF_BASIS = ["cx", "u", "h", "x", "p", "cp", "ccx", "cswap", "swap", "rz", "cz"]


def _nbits(N: int) -> int:
    return N.bit_length()


def valid_bases(N: int) -> list[int]:
    return [a for a in range(2, N) if math.gcd(a, N) == 1]


def classical_order(a: int, N: int) -> int:
    r, v = 1, a % N
    while v != 1:
        v, r = (v * a) % N, r + 1
    return r


# ---------------------------------------------------------------- build
def _mult15(b: int) -> QuantumCircuit:
    """Textbook in-place |x> -> |b x mod 15> on 4 qubits (little-endian), valid for x in 1..14."""
    qc = QuantumCircuit(4, name=f"x{b}mod15")
    if b in (2, 13):
        qc.swap(2, 3); qc.swap(1, 2); qc.swap(0, 1)
    if b in (7, 8):
        qc.swap(0, 1); qc.swap(1, 2); qc.swap(2, 3)
    if b in (4, 11):
        qc.swap(1, 3); qc.swap(0, 2)
    if b in (7, 11, 13, 14):
        qc.x(range(4))
    if b not in (1, 2, 4, 7, 8, 11, 13, 14):
        raise ValueError(f"no explicit network for b={b} mod 15")
    return qc


def _mult_perm(b: int, N: int, n: int) -> UnitaryGate:
    """Dense permutation unitary for |x> -> |b x mod N> (x<N), identity for x>=N. NON-SCALABLE."""
    import numpy as np
    dim = 2 ** n
    U = np.zeros((dim, dim))
    for x in range(dim):
        U[(b * x) % N if x < N else x, x] = 1
    return UnitaryGate(U, label=f"x{b}mod{N}")


def _build_qiskit(N: int, a: int, t: int, backend: str) -> QuantumCircuit:
    n = _nbits(N)
    qc = QuantumCircuit(t + n, name=f"shor_N{N}_a{a}")
    cnt, work = list(range(t)), list(range(t, t + n))
    qc.h(cnt)
    qc.x(work[0])  # |1>
    for k in range(t):
        b = pow(a, 2 ** k, N)
        if b == 1:
            continue  # identity power: skip (this is the "compiled" shortcut only in the sense of a classical precompute)
        gate = _mult15(b).to_gate() if backend == "explicit" else _mult_perm(b, N, n)
        qc.append(gate.control(1), [cnt[k]] + work)
    qc.append(QFTGate(t).inverse(), cnt)
    qc.metadata = {"counting": cnt, "t": t}
    return qc


def _build_qrisp(N: int, a: int, t: int) -> QuantumCircuit:
    from qrisp import QFT, QuantumFloat, QuantumModulus, control, h
    qg = QuantumModulus(N)
    qg[:] = 1
    qpe = QuantumFloat(t, exponent=-t)
    h(qpe)
    b = a
    for i in range(t):
        with control(qpe[i]):
            qg *= b
        b = (b * b) % N
    QFT(qpe, inv=True)
    qrc = qpe.qs.compile()
    ids = [q.identifier for q in qrc.qubits]
    cnt = [ids.index(q.identifier) for q in qpe.reg]
    qc = qrc.to_qiskit()
    qc.name = f"shor_N{N}_a{a}"
    qc.metadata = {"counting": cnt, "t": t}
    return qc


def build(intent: dict) -> QuantumCircuit:
    """Intent -> logical order-finding circuit (no measurements). metadata['counting'] lists phase qubits."""
    assert intent.get("algorithm") == "shor" and intent.get("level", "logical") == "logical"
    N, a = int(intent["N"]), int(intent["a"])
    if math.gcd(a, N) != 1 or not 1 < a < N:
        raise ValueError(f"a={a} invalid for N={N}")
    t = int(intent.get("t", 2 * _nbits(N)))
    backend = intent.get("backend") or ("explicit" if N == 15 else "qrisp")
    qc = _build_qrisp(N, a, t) if backend == "qrisp" else _build_qiskit(N, a, t, backend)
    qc.metadata.update({"N": N, "a": a, "backend": backend})
    return qc


def reference(qc: QuantumCircuit) -> QuantumCircuit:
    """Flatten to standard gates (no optimisation, no routing) so QCEC can parse it."""
    ref = transpile(qc, basis_gates=REF_BASIS, optimization_level=0)
    ref.metadata = dict(qc.metadata)
    return ref


# ---------------------------------------------------------------- lower
def coupling(target: str, nq: int) -> CouplingMap:
    if target == "line":
        return CouplingMap.from_line(nq)
    if target == "heavyhex":
        d = 3
        while (5 * d * d - 2 * d - 1) // 2 < nq:
            d += 2
        return CouplingMap.from_heavy_hex(d)
    raise ValueError(target)


def lower(qc: QuantumCircuit, target: str, opt: int, seed: int = 7) -> QuantumCircuit:
    out = transpile(qc, basis_gates=BASIS, coupling_map=coupling(target, qc.num_qubits),
                    optimization_level=opt, seed_transpiler=seed)
    out.metadata = dict(qc.metadata)
    return out


# ---------------------------------------------------------------- verify
def verify(original: QuantumCircuit, lowered: QuantumCircuit, timeout: float = 120.0) -> dict:
    from mqt import qcec
    t0 = time.perf_counter()
    # ZX checker is disabled: it cannot conclude on arbitrary-angle QFT rotations and, in the
    # parallel portfolio, occasionally left the overall verdict at no_information (seen once at opt 3).
    res = qcec.verify(reference(original), lowered, timeout=timeout, run_zx_checker=False, parallel=False)
    j = json.loads(res.json()) if isinstance(res.json(), str) else res.json()
    return {"verdict": str(res.equivalence).split(".")[-1], "check_time_s": res.check_time,
            "wall_s": time.perf_counter() - t0,
            "checkers": {c["checker"]: c["equivalence"] for c in j.get("checkers", [])}}


# ---------------------------------------------------------------- simulate + post-process
def with_measure(qc: QuantumCircuit) -> QuantumCircuit:
    """Measure the counting qubits (logical indices, mapped through layout if lowered)."""
    cnt = qc.metadata["counting"]
    if qc.layout is not None:
        final = qc.layout.final_index_layout()
        cnt = [final[i] for i in cnt]
    m = qc.copy()
    from qiskit.circuit import ClassicalRegister
    cr = ClassicalRegister(len(cnt), "c")
    m.add_register(cr)
    m.measure(cnt, cr)
    return m


def noise_model(p1: float = 1e-3, p2: float = 1e-2):
    from qiskit_aer.noise import NoiseModel, depolarizing_error
    nm = NoiseModel()
    nm.add_all_qubit_quantum_error(depolarizing_error(p1, 1), ["sx", "x"])
    nm.add_all_qubit_quantum_error(depolarizing_error(p2, 2), ["cx"])
    return nm


def simulate(qc: QuantumCircuit, shots: int = 2048, noisy: bool = False, seed: int = 11) -> dict:
    from qiskit_aer import AerSimulator
    sim = AerSimulator(noise_model=noise_model() if noisy else None, seed_simulator=seed)
    circ = with_measure(qc)
    if not noisy:
        circ = transpile(circ, sim, optimization_level=0)
    return sim.run(circ, shots=shots).result().get_counts()


def factors_from_phase(y: int, t: int, a: int, N: int):
    """Continued fractions on y/2^t -> r; returns (r, (p, q)) or (r, None)."""
    r = Fraction(y, 2 ** t).limit_denominator(N).denominator
    if pow(a, r, N) != 1 or r % 2:
        return r, None
    x = pow(a, r // 2, N)
    if x == N - 1:
        return r, None
    p, q = math.gcd(x - 1, N), math.gcd(x + 1, N)
    return (r, tuple(sorted((p, q)))) if 1 < p < N and p * q == N else (r, None)


def postprocess(counts: dict, qc: QuantumCircuit) -> dict:
    N, a, t = qc.metadata["N"], qc.metadata["a"], qc.metadata["t"]
    shots = sum(counts.values())
    ok_r = ok_f = 0
    found = set()
    r_true = classical_order(a, N)
    for bits, c in counts.items():
        r, f = factors_from_phase(int(bits.replace(" ", ""), 2), t, a, N)
        ok_r += c if r == r_true else 0
        if f:
            ok_f += c
            found.add(f)
    return {"r_true": r_true, "p_order": ok_r / shots, "p_factor": ok_f / shots,
            "factors": sorted(found), "shots": shots}


# ---------------------------------------------------------------- emit
def t_count(qc: QuantumCircuit) -> dict:
    """Exact T-count of the arithmetic (ccx/cswap/mcx-free part) plus approximate full Clifford+T count."""
    ref = reference(qc)
    ops = ref.count_ops()
    exact_arith = 7 * (ops.get("ccx", 0) + ops.get("cswap", 0))
    out = {"t_exact_toffoli_like": exact_arith, "ccx": ops.get("ccx", 0), "cswap": ops.get("cswap", 0)}
    if qc.num_qubits <= 16:
        ct = transpile(ref, basis_gates=CLIFFORD_T, optimization_level=1).count_ops()
        out["t_full_approx"] = ct.get("t", 0) + ct.get("tdg", 0)
    return out


def metrics(qc: QuantumCircuit) -> dict:
    nontriv = [q for q in range(qc.num_qubits) if any(q in [qc.find_bit(x).index for x in i.qubits] for i in qc.data)]
    return {"qubits": qc.num_qubits, "active_qubits": len(nontriv), "depth": qc.depth(),
            "twoq": sum(1 for i in qc.data if i.operation.num_qubits == 2),
            "ops": {k: int(v) for k, v in qc.count_ops().items()}}


def emit_qasm(qc: QuantumCircuit) -> str:
    return qasm3.dumps(qc)


def run_pipeline(intent: dict, targets=("line", "heavyhex"), opts=(1, 3), shots=2048,
                 noisy=True, do_verify=True, outdir: str | None = None) -> dict:
    rec = {"intent": intent, "stages": {}}
    t0 = time.perf_counter(); qc = build(intent); rec["stages"]["build_s"] = time.perf_counter() - t0
    rec["logical"] = metrics(reference(qc)); rec["logical"]["backend"] = qc.metadata["backend"]
    t0 = time.perf_counter(); rec["tcount"] = t_count(qc); rec["stages"]["tcount_s"] = time.perf_counter() - t0
    rec["lowered"] = []
    for tg in targets:
        for o in opts:
            t0 = time.perf_counter(); low = lower(qc, tg, o); lt = time.perf_counter() - t0
            row = {"target": tg, "opt": o, "lower_s": lt, **metrics(low)}
            row.pop("ops")
            if do_verify:
                row["qcec"] = verify(qc, low)
            if tg == "line" and o == 3:
                t0 = time.perf_counter()
                row["ideal"] = postprocess(simulate(low, shots), qc)
                row["sim_ideal_s"] = time.perf_counter() - t0
                if noisy:
                    t0 = time.perf_counter()
                    row["noisy"] = postprocess(simulate(low, shots, noisy=True), qc)
                    row["sim_noisy_s"] = time.perf_counter() - t0
                if outdir:
                    with open(f"{outdir}/shor_N{intent['N']}_a{intent['a']}_line_o3.qasm", "w") as f:
                        f.write(emit_qasm(low))
            rec["lowered"].append(row)
    if outdir:
        with open(f"{outdir}/metrics_N{intent['N']}_a{intent['a']}_{qc.metadata['backend']}.json", "w") as f:
            json.dump(rec, f, indent=1, default=str)
    return rec
