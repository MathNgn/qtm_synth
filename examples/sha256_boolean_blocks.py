"""SHA-256 Boolean blocks Ch and Maj as reversible bit-flip circuits, checked.

Feasibility probe for research/14_post_quantum_bitcoin_tie_in.md.  Each block is a 4-qubit
map |x, y, z, t> -> |x, y, z, t XOR f(x, y, z)> with qubit 0 = x, 1 = y, 2 = z, 3 = t:

    Ch(x, y, z)  = (x AND y) XOR (NOT x AND z)
    Maj(x, y, z) = (x AND y) XOR (x AND z) XOR (y AND z)

Forms built for each block:
  minterm   one 3-control MCX per on-set minterm (naive)
  sop_dsop  qtm_synth.optimize minimum SOP cover (TopoSpine if present), made disjoint
  pprm      positive-polarity Reed-Muller ESOP (algebraic normal form), one gate per term
  fprm      best fixed-polarity Reed-Muller ESOP (qtm_synth.optimize.oracle.best_fprm)
  search    exhaustive search: exactly one Toffoli, fewest CNOTs, no ancilla

Every form is checked on all 16 basis states (full permutation, so the inputs must be
restored) and against the minterm form with qtm_synth.verify.check_equivalence (MQT QCEC).
The search also proves, by an affinity test, that zero Toffolis is impossible.

Run:  python examples/sha256_boolean_blocks.py
Writes examples/out/sha256_boolean_blocks.json
"""
from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path
from typing import Callable

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister

from qtm_synth.optimize.cubecover import minimize
from qtm_synth.optimize.oracle import (best_fprm, bitflip_circuit, dsop_from_cover, lower_basis,
                                       reed_muller, two_qubit_count)
from qtm_synth.verify import check_equivalence

OUT = Path(__file__).resolve().parent / "out" / "sha256_boolean_blocks.json"
N_IN, N_Q = 3, 4

FUNCS: dict[str, Callable[[int, int, int], int]] = {
    "Ch": lambda x, y, z: (x & y) ^ ((1 - x) & z),
    "Maj": lambda x, y, z: (x & y) ^ (x & z) ^ (y & z),
}


def on_set(f: Callable[[int, int, int], int]) -> list[int]:
    return [m for m in range(8) if f(m & 1, (m >> 1) & 1, (m >> 2) & 1)]


def target_perm(f: Callable[[int, int, int], int]) -> np.ndarray:
    """Basis permutation of the 4-qubit bit-flip oracle (bit i of the index = qubit i)."""
    return np.array([s ^ (f(s & 1, (s >> 1) & 1, (s >> 2) & 1) << 3) for s in range(16)])


# ------------------------------------------------------------------ classical permutation check

def circuit_perm(qc: QuantumCircuit) -> list[int] | None:
    """Simulate a circuit of x/cx/ccx/mcx gates on each basis state; None if not a permutation."""
    out = []
    for s in range(1 << qc.num_qubits):
        v = s
        for inst in qc.data:
            idx = [qc.find_bit(q).index for q in inst.qubits]
            name = inst.operation.name
            if name in ("x", "cx", "ccx", "mcx"):
                *ctrl, tgt = idx
                if all((v >> c) & 1 for c in ctrl):
                    v ^= 1 << tgt
            else:
                return None
        out.append(v)
    return out


def logical_counts(qc: QuantumCircuit) -> dict[str, int]:
    """Gate counts by number of controls: x (0), cx (1), toffoli (2), mcx3 (3)."""
    out = {"mcx3": 0, "toffoli": 0, "cx": 0, "x": 0}
    names = {0: "x", 1: "cx", 2: "toffoli", 3: "mcx3"}
    for inst in qc.data:
        out[names[len(inst.qubits) - 1]] += 1
    return out


# ------------------------------------------------------------------ exhaustive one-Toffoli search

def _apply_cnot(key: int, c: int, t: int) -> int:
    """Linear map stored as 4 columns of 4 bits; compose CNOT(c, t) after it."""
    cols = [(key >> (4 * i)) & 0xF for i in range(4)]
    cols = [v ^ (1 << t) if (v >> c) & 1 else v for v in cols]
    return sum(v << (4 * i) for i, v in enumerate(cols))


def gl4_bfs() -> dict[int, list[tuple[int, int]]]:
    """Shortest CNOT sequence (applied in list order) for every element of GL(4, 2)."""
    ident = sum((1 << i) << (4 * i) for i in range(4))
    paths = {ident: []}
    dq = deque([ident])
    gens = [(c, t) for c in range(4) for t in range(4) if c != t]
    while dq:
        k = dq.popleft()
        for c, t in gens:
            k2 = _apply_cnot(k, c, t)
            if k2 not in paths:
                paths[k2] = paths[k] + [(c, t)]
                dq.append(k2)
    return paths


def _perm_of(key: int) -> np.ndarray:
    cols = [(key >> (4 * i)) & 0xF for i in range(4)]
    p = np.zeros(16, dtype=np.int64)
    for s in range(16):
        for i in range(4):
            if (s >> i) & 1:
                p[s] ^= cols[i]
    return p


def is_affine(p: np.ndarray) -> bool:
    g = p ^ p[0]
    return all(g[s] == np.bitwise_xor.reduce([g[1 << i] for i in range(4) if (s >> i) & 1] or [0])
               for s in range(16))


def one_toffoli_search(T: np.ndarray, paths: dict[int, list[tuple[int, int]]]) -> dict:
    """Min CNOT count over circuits A2 . Toffoli . A1 (A1, A2 affine: CNOTs + X) equal to T."""
    keys = np.array(list(paths), dtype=np.int64)
    dist = np.array([len(paths[int(k)]) for k in keys])
    perms = np.stack([_perm_of(int(k)) for k in keys])  # perms[j][s] = M_j s
    key_of = {int(k): j for j, k in enumerate(keys)}
    bits = [(s >> np.arange(4)) & 1 for s in range(16)]
    best = None
    for c1 in range(4):
        for c2 in range(c1 + 1, 4):
            for t in range(4):
                if t in (c1, c2):
                    continue
                tof = np.array([s ^ (1 << t) if (s >> c1) & 1 and (s >> c2) & 1 else s
                                for s in range(16)])
                for w in range(16):
                    # A1^{-1}(s) = M s ^ w ; A2 = T . A1^{-1} . Tof^{-1}   (Tof is an involution)
                    a2 = T[(perms[:, tof]) ^ w]
                    g = a2 ^ a2[:, :1]
                    cols = g[:, [1, 2, 4, 8]]
                    pred = np.zeros_like(g)
                    for s in range(16):
                        for i in range(4):
                            if bits[s][i]:
                                pred[:, s] ^= cols[:, i]
                    ok = np.nonzero((pred == g).all(axis=1))[0]
                    for j in ok:
                        k2 = int(sum(int(cols[j, i]) << (4 * i) for i in range(4)))
                        if k2 not in key_of:
                            continue
                        cost = int(dist[j]) + len(paths[k2])
                        # input-side X mask: A1(s) = M^{-1} s ^ M^{-1} w
                        minv = np.argsort(perms[j])
                        v1 = int(minv[w])
                        nx = bin(v1).count("1") + bin(int(a2[j, 0])).count("1")
                        cand = (cost, nx)
                        if best is None or cand < best["score"]:
                            best = {"score": cand, "M": int(keys[j]), "w": w, "tof": (c1, c2, t),
                                    "L2": k2, "v2": int(a2[j, 0]), "v1": v1}
    return best


def build_search_circuit(best: dict, paths: dict[int, list[tuple[int, int]]], name: str) -> QuantumCircuit:
    """Rebuild the circuit X(v2) . L2 . Tof . X(v1) . L1 with L1 = M^{-1}."""
    q = QuantumRegister(N_Q, "q")
    qc = QuantumCircuit(q, name=name)
    for c, t in reversed(paths[best["M"]]):  # CNOTs are involutions: reversed path is M^{-1}
        qc.cx(c, t)
    for i in range(4):
        if (best["v1"] >> i) & 1:
            qc.x(i)
    c1, c2, t = best["tof"]
    qc.ccx(c1, c2, t)
    for c, t2 in paths[best["L2"]]:
        qc.cx(c, t2)
    for i in range(4):
        if (best["v2"] >> i) & 1:
            qc.x(i)
    return qc


def esop_circuit(cubes: list[str], name: str) -> QuantumCircuit:
    qc = bitflip_circuit(cubes, N_IN, name=name)
    return qc


def main() -> None:
    t0 = time.time()
    paths = gl4_bfs()
    bfs_s = time.time() - t0
    report: dict = {"gl4_2_size": len(paths), "gl4_2_max_cnot_depth": max(map(len, paths.values())),
                    "bfs_seconds": round(bfs_s, 2), "blocks": {}}
    for fname, f in FUNCS.items():
        on = on_set(f)
        T = target_perm(f)
        forms: dict[str, tuple[QuantumCircuit, dict]] = {}
        forms["minterm"] = (esop_circuit(["".join("1" if (m >> i) & 1 else "0" for i in range(3))
                                          for m in on], f"{fname}_minterm"), {})
        cover = minimize(on, N_IN)
        dsop = dsop_from_cover(cover.cubes)
        forms["sop_dsop"] = (esop_circuit(dsop, f"{fname}_dsop"),
                             {"sop_cover": cover.cubes, "sop_method": cover.method,
                              "sop_certified_optimal": cover.certified_optimal, "dsop_cubes": dsop})
        pprm = reed_muller(on, N_IN, 0)
        forms["pprm"] = (esop_circuit(pprm, f"{fname}_pprm"), {"cubes": pprm})
        fprm, pol = best_fprm(on, N_IN)
        forms["fprm"] = (esop_circuit(fprm, f"{fname}_fprm"), {"cubes": fprm, "polarity": pol})
        t1 = time.time()
        best = one_toffoli_search(T, paths)
        search_s = time.time() - t1
        forms["search"] = (build_search_circuit(best, paths, f"{fname}_search"),
                           {"search_seconds": round(search_s, 2), "toffoli_placement": best["tof"],
                            "min_cnot_with_one_toffoli": best["score"][0],
                            "x_gates": best["score"][1]})
        ref = forms["minterm"][0]
        block = {"on_set": on, "zero_toffoli_possible": bool(is_affine(T)), "forms": {}}
        for key, (qc, meta) in forms.items():
            perm = circuit_perm(qc)
            tt_ok = perm is not None and list(perm) == [int(v) for v in T]
            eq = check_equivalence(ref, qc, timeout_s=60.0)
            low = lower_basis(qc)
            block["forms"][key] = {
                **meta, "logical": logical_counts(qc), "truth_table_ok": tt_ok,
                "qcec_vs_minterm": eq.to_dict(), "lowered_two_qubit": two_qubit_count(low),
                "lowered_ops": {k: int(v) for k, v in low.count_ops().items()},
            }
        report["blocks"][fname] = block

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, default=str))
    print(f"GL(4,2): {report['gl4_2_size']} elements, max CNOT distance "
          f"{report['gl4_2_max_cnot_depth']} ({report['bfs_seconds']} s)")
    print(f"{'block':5} {'form':9} {'mcx3':>4} {'ccx':>4} {'cx':>3} {'x':>3} {'tt':>3} "
          f"{'qcec':>22} {'2q(lowered)':>11}")
    for fname, block in report["blocks"].items():
        for key, r in block["forms"].items():
            lg = r["logical"]
            print(f"{fname:5} {key:9} {lg['mcx3']:>4} {lg['toffoli']:>4} {lg['cx']:>3} {lg['x']:>3} "
                  f"{'ok' if r['truth_table_ok'] else 'NO':>3} {r['qcec_vs_minterm']['verdict']:>22} "
                  f"{r['lowered_two_qubit']:>11}")
        print(f"{fname}: zero-Toffoli (affine) possible = {block['zero_toffoli_possible']}")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
