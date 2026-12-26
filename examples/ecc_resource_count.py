"""Count resources of Qualtran's elliptic-curve point addition (ECAdd).

Feasibility probe for research/14_post_quantum_bitcoin_tie_in.md. Qualtran 0.7.0's
``qualtran.bloqs.cryptography.ecc.ECAdd`` follows Litinski 2023,
"How to compute a 256-bit elliptic curve private key with only 50 million Toffoli
gates" (https://arxiv.org/abs/2306.08585), as its docstring states. Counts come from
Qualtran's own call-graph cost model (QECGatesCost, QubitCount); nothing here is a
circuit we built or checked for equivalence.

Run:  python examples/ecc_resource_count.py
Writes examples/out/ecc_resource_count.json
"""
from __future__ import annotations

import json
import signal
import time
from pathlib import Path

import sympy
from qualtran.bloqs.cryptography.ecc import ECAdd
from qualtran.resource_counting import QECGatesCost, QubitCount, get_cost_value

OUT = Path(__file__).resolve().parent / "out" / "ecc_resource_count.json"

# Qualtran's Montgomery multiplier asserts 2*p - 1 < 2**n, so each prime is below 2**(n-1).
CONCRETE = [(8, 127), (16, 32749), (32, 2147483647)]
QUBIT_BUDGET_S = 30  # QubitCount walks the full decomposition; skip if slower than this.


class _Timeout(Exception):
    pass


def _alarm(_sig, _frm):  # pragma: no cover - signal handler
    raise _Timeout()


def gate_row(n, p, window_size: int = 1) -> dict:
    """Return Qualtran's QEC gate counts for ECAdd(n, mod=p)."""
    t0 = time.time()
    g = get_cost_value(ECAdd(n, mod=p, window_size=window_size), QECGatesCost())
    tc = g.total_t_and_ccz_count()
    return {
        "toffoli": g.toffoli, "cswap": g.cswap, "and_bloq": g.and_bloq,
        "clifford": g.clifford, "measurement": g.measurement, "t": g.t,
        "toffoli_equivalent_ccz": tc["n_ccz"], "extra_t": tc["n_t"],
        "seconds": round(time.time() - t0, 3),
    }


def qubit_row(n, p) -> dict:
    """Peak qubit count from Qualtran's QubitCount, under a time budget."""
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(QUBIT_BUDGET_S)
    t0 = time.time()
    try:
        q = int(get_cost_value(ECAdd(n, mod=p), QubitCount()))
        return {"qubits": q, "seconds": round(time.time() - t0, 3)}
    except _Timeout:
        return {"qubits": None, "seconds": None, "note": f"skipped, over {QUBIT_BUDGET_S}s"}
    finally:
        signal.alarm(0)


def main() -> None:
    rows = []
    for n, p in CONCRETE:
        r = {"n": n, "p": p, **gate_row(n, p)}
        r.update(qubit_row(n, p) if n <= 16 else {"qubits": None, "note": "not attempted (slow)"})
        rows.append(r)

    ns, ps = sympy.symbols("n p", positive=True, integer=True)
    sym = get_cost_value(ECAdd(ns, mod=ps), QECGatesCost())
    formulas = {k: str(sympy.simplify(getattr(sym, k))) for k in ("toffoli", "cswap", "and_bloq", "clifford")}
    at256 = {k: int(sympy.sympify(getattr(sym, k)).subs(ns, 256)) for k in ("toffoli", "cswap", "and_bloq", "clifford")}
    at256["toffoli_equivalent_ccz"] = at256["toffoli"] + at256["cswap"] + at256["and_bloq"]
    # Cross-check: the symbolic formula must reproduce every concrete count.
    for r in rows:
        for k in ("toffoli", "cswap", "and_bloq"):
            assert int(sympy.sympify(getattr(sym, k)).subs(ns, r["n"])) == r[k], (k, r["n"])

    published = [  # point-addition operating points, as quoted in the research note
        ("Google/Babbush et al. low-gate (ZK-attested cap)", 1425, 2.1e6, "https://eprint.iacr.org/2026/625 via https://quantum.starkware.co/research/ecdsa-resource-estimates"),
        ("Schrottenloher gate-optimized (open)", 1462, 2.06e6, "https://arxiv.org/abs/2606.02235 via StarkWare table"),
        ("ECDSA.Fail baseline", 2715, 3960753, "https://arxiv.org/pdf/2609.09582v2"),
        ("ECDSA.Fail record 17 Dec 2026", 1223, 715176, "https://quantum.starkware.co/research/ecdsa-resource-estimates"),
    ]
    out = {
        "qualtran_reference": "Litinski 2023, arXiv:2306.08585",
        "bloq": "qualtran.bloqs.cryptography.ecc.ECAdd(window_size=1)",
        "concrete": rows, "symbolic": formulas, "symbolic_at_n256": at256,
        "published_point_addition": [dict(zip(("name", "qubits", "toffoli", "source"), x)) for x in published],
        "caveats": [
            "toffoli_equivalent_ccz = toffoli + cswap + and_bloq, as Qualtran's total_t_and_ccz_count reports; "
            "and_bloq uncompute is measurement-based and free.",
            "n=256 uses the symbolic formula; a concrete n=256 ECAdd is rejected for secp256k1's p because "
            "Qualtran requires 2p-1 < 2**n.",
            "Counts are Qualtran's model, not an equivalence-checked circuit.",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, default=str))

    print(f"{'n':>4} {'p':>11} {'toffoli':>8} {'cswap':>9} {'and':>9} {'tof-eq':>10} {'clifford':>10} {'qubits':>7}")
    for r in rows:
        print(f"{r['n']:>4} {r['p']:>11} {r['toffoli']:>8} {r['cswap']:>9} {r['and_bloq']:>9} "
              f"{r['toffoli_equivalent_ccz']:>10} {r['clifford']:>10} {str(r['qubits']):>7}")
    a = at256
    print(f"{256:>4} {'(symbolic)':>11} {a['toffoli']:>8} {a['cswap']:>9} {a['and_bloq']:>9} "
          f"{a['toffoli_equivalent_ccz']:>10} {a['clifford']:>10} {'-':>7}")
    print("formulas:", formulas)
    for name, q, t, _ in published:
        print(f"published: {name}: Q={q} T={t:,.0f}")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
