"""Phase oracles from Boolean functions, with cube-cover optimization and checks.

A phase oracle maps ``|x> -> (-1)^f(x) |x>``.  Built as one multi-controlled Z per cube,
the phases MULTIPLY, so a list of cubes computes the XOR of the cubes (ESOP semantics),
not their OR (SOP semantics).  A minimum SOP cover is usually not disjoint, so it cannot
be used as is.  This module builds several cube lists that are valid ESOPs of ``f``:

* ``minterm``  one multi-controlled Z per ON minterm (the baseline)
* ``dsop``     the minimized SOP cover made disjoint by disjoint-sharp (disjoint => XOR = OR)
* ``sop_ie``   the minimized SOP cover used directly plus inclusion-exclusion mod 2
               correction cubes (pairwise, triple, ... intersections), cancelled and merged
* ``fprm``     fixed-polarity Reed-Muller form (best polarity; ``pprm`` = all positive)
* ``esop``     a small exorcism-style heuristic (cancel, merge distance-1, exorlink
               distance-2) seeded from the forms above
* ``diagonal`` Qiskit's DiagonalGate (a phase-polynomial / Walsh construction; no cubes)

Every variant is checked: (1) the XOR-of-cubes truth table equals ``f`` (classical);
(2) MQT QCEC against the baseline circuit; (3) QCEC on the bit-flip form
``|x,y> -> |x, y XOR f(x)>`` against the bit-flip baseline, which is phase-faithful (QCEC
cannot tell ``U_f`` from ``-U_f = U_{not f}`` on phase oracles); (4) an exact numeric check
of the transpiled circuit's unitary, global phase included, against ``diag((-1)^f)``.

Bit order: minterm ``m`` has variable ``i`` = ``(m >> i) & 1`` = qubit ``i``.  Cube strings
index variables left to right (see ``cubecover``).
"""

from __future__ import annotations

import ast
import math
import random
import time
from collections import Counter
from functools import lru_cache
from typing import Any, Callable, Iterable, Sequence

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister, transpile

from .cubecover import (
    cube_minterms,
    disjoint_sharp,
    intersect,
    literals,
    minimize,
    minterm_cube,
    truth_table_xor,
)

BASIS = ["rz", "sx", "x", "cx"]
SEED = 7
OPT_LEVEL = 2
CUBE_METHODS = ("minterm", "dsop", "sop_ie", "pprm", "fprm", "esop")
METHODS = CUBE_METHODS + ("diagonal",)

# --------------------------------------------------------------------------- parsing


def _eval_expr(expr: str, n: int) -> list[int]:
    tree = ast.parse(expr.replace("!", " not ").replace("&&", "&").replace("||", "|"),
                     mode="eval")

    def ev(node: ast.AST, x: int) -> int:
        if isinstance(node, ast.Expression):
            return ev(node.body, x)
        if isinstance(node, ast.Name):
            if node.id[0] in "xX" and node.id[1:].isdigit():
                i = int(node.id[1:])
                if i >= n:
                    raise ValueError(f"variable {node.id} needs n > {i}")
                return (x >> i) & 1
            raise ValueError(f"unknown name {node.id!r}; use x0..x{n - 1}")
        if isinstance(node, ast.Constant) and node.value in (0, 1, True, False):
            return int(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.Invert)):
            return 1 - ev(node.operand, x)
        if isinstance(node, ast.BoolOp):
            vals = [ev(v, x) for v in node.values]
            return int(all(vals)) if isinstance(node.op, ast.And) else int(any(vals))
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left, x), ev(node.right, x)
            if isinstance(node.op, ast.BitAnd):
                return a & b
            if isinstance(node.op, ast.BitOr):
                return a | b
            if isinstance(node.op, ast.BitXor):
                return a ^ b
        raise ValueError(f"unsupported expression element: {ast.dump(node)[:60]}")

    return [m for m in range(1 << n) if ev(tree, m)]


def parse_function(spec: Any, n: int) -> list[int]:
    """ON set from: iterable of ints / Qiskit bit strings, a truth-table string of length
    2**n (character k is f(k)), a single Qiskit bit string of length n, or an expression
    in x0..x{n-1} using & | ^ ~ ! and/or/not and parentheses."""
    if isinstance(spec, str):
        s = spec.strip().replace(" ", "")
        if s and set(s) <= {"0", "1"} and len(s) == (1 << n) and len(s) != n:
            return [k for k, ch in enumerate(s) if ch == "1"]
        if s and set(s) <= {"0", "1"} and len(s) == n:
            return [int(s, 2)]
        return _eval_expr(spec, n)
    out: set[int] = set()
    for v in spec:
        if isinstance(v, str):
            v = v.strip()
            if len(v) != n or set(v) - {"0", "1"}:
                raise ValueError(f"marked bit string {v!r} must have {n} characters 0/1")
            out.add(int(v, 2))
        else:
            if isinstance(v, bool) or not 0 <= int(v) < (1 << n):
                raise ValueError(f"marked state {v!r} out of range for n={n}")
            out.add(int(v))
    return sorted(out)


# --------------------------------------------------------------------------- circuits


def _mcz(qc: QuantumCircuit, qubits: Sequence[int]) -> None:
    if len(qubits) == 1:
        qc.z(qubits[0])
    elif len(qubits) == 2:
        qc.cz(qubits[0], qubits[1])
    else:
        t = qubits[-1]
        qc.h(t)
        qc.mcx(list(qubits[:-1]), t)
        qc.h(t)


def phase_circuit(cubes: Iterable[str], n: int, name: str = "oracle") -> QuantumCircuit:
    """Product of multi-controlled Z gates, one per cube (computes XOR of the cubes)."""
    q = QuantumRegister(n, "x")
    qc = QuantumCircuit(q, name=name)
    for c in cubes:
        lits = [i for i, ch in enumerate(c) if ch != "-"]
        zeros = [i for i, ch in enumerate(c) if ch == "0"]
        if not lits:
            qc.global_phase += math.pi  # constant-1 term: a global -1
            continue
        for i in zeros:
            qc.x(i)
        _mcz(qc, lits)
        for i in zeros:
            qc.x(i)
    return qc


def bitflip_circuit(cubes: Iterable[str], n: int, name: str = "oracle_bitflip") -> QuantumCircuit:
    """|x, y> -> |x, y XOR (XOR of cubes)(x)>; the ancilla y is qubit n."""
    q = QuantumRegister(n, "x")
    a = QuantumRegister(1, "y")
    qc = QuantumCircuit(q, a, name=name)
    for c in cubes:
        lits = [i for i, ch in enumerate(c) if ch != "-"]
        zeros = [i for i, ch in enumerate(c) if ch == "0"]
        for i in zeros:
            qc.x(i)
        if not lits:
            qc.x(n)
        else:
            qc.mcx(lits, n)
        for i in zeros:
            qc.x(i)
    return qc


def diagonal_circuit(on_set: Iterable[int], n: int) -> QuantumCircuit:
    from qiskit.circuit.library import DiagonalGate

    on = set(on_set)
    q = QuantumRegister(n, "x")
    qc = QuantumCircuit(q, name="oracle_diagonal")
    qc.append(DiagonalGate([-1.0 if m in on else 1.0 for m in range(1 << n)]), list(range(n)))
    return qc


def lower_basis(qc: QuantumCircuit) -> QuantumCircuit:
    """Fixed, seeded transpile used for all cost comparisons (no coupling map).

    ``qubits_initially_zero=False`` is essential: Qiskit's default (True) lets the
    synthesis of a multi-controlled X borrow an idle wire as a clean ancilla, which is
    only correct if that wire starts in |0>.  An oracle is a block applied mid-circuit,
    so it must be correct as a unitary; with the default, a 4-literal cube on 5 qubits
    lowered to a circuit QCEC reports not_equivalent (found by examples/oracle_cover_study.py).
    """
    return transpile(qc, basis_gates=BASIS, optimization_level=OPT_LEVEL, seed_transpiler=SEED,
                     qubits_initially_zero=False)


def two_qubit_count(qc: QuantumCircuit) -> int:
    return sum(1 for inst in qc.data if inst.operation.num_qubits == 2)


@lru_cache(maxsize=None)
def mcz_cost(k: int) -> int:
    """Two-qubit gates of one k-literal multi-controlled Z after ``lower_basis``."""
    if k <= 1:
        return 0
    return two_qubit_count(lower_basis(phase_circuit(["1" * k], k)))


def est_cost(cubes: Iterable[str]) -> int:
    return sum(mcz_cost(literals(c)) for c in cubes)


# --------------------------------------------------------------------------- ESOP algebra

_SET = {"0": 1, "1": 2, "-": 3}
_LIT = {1: "0", 2: "1", 3: "-"}


def _xor_lit(a: str, b: str) -> str:
    """Literal whose indicator is the XOR of two different literals' indicators."""
    return _LIT[_SET[a] ^ _SET[b]]


def _cancel(cubes: Iterable[str]) -> list[str]:
    cnt = Counter(cubes)
    return sorted(c for c, k in cnt.items() if k % 2)


def esop_merge(cubes: Iterable[str]) -> list[str]:
    """Cancel equal pairs and merge distance-1 pairs until neither applies."""
    cur = _cancel(cubes)
    changed = True
    while changed:
        changed = False
        for i in range(len(cur)):
            for j in range(i + 1, len(cur)):
                a, b = cur[i], cur[j]
                diff = [k for k in range(len(a)) if a[k] != b[k]]
                if len(diff) == 1:
                    k = diff[0]
                    m = a[:k] + _xor_lit(a[k], b[k]) + a[k + 1:]
                    cur = _cancel([c for t, c in enumerate(cur) if t not in (i, j)] + [m])
                    changed = True
                    break
            if changed:
                break
    return cur


def _exorlinks(a: str, b: str) -> list[tuple[str, str]]:
    """Equivalent two-cube rewrites of a XOR b for cubes at distance 2."""
    diff = [k for k in range(len(a)) if a[k] != b[k]]
    if len(diff) != 2:
        return []
    out = []
    for i, j in (diff, diff[::-1]):
        for x, y in ((a, b), (b, a)):
            d_i, d_j = _xor_lit(x[i], y[i]), _xor_lit(x[j], y[j])
            c1 = list(x)
            c1[i] = d_i  # (D_i, X_j, R)
            c2 = list(y)
            c2[j] = d_j  # (Y_i, D_j, R)
            out.append(("".join(c1), "".join(c2)))
    return out


def exorcism(seed_cubes: Iterable[str], *, seed: int = SEED, max_rounds: int = 60,
             time_budget_s: float = 5.0) -> list[str]:
    """Small exorcism-style ESOP heuristic: improve the estimated two-qubit cost by
    exorlink-2 rewrites followed by merging; random cost-neutral moves to escape plateaus."""
    rng = random.Random(seed)
    t0 = time.perf_counter()
    cur = esop_merge(seed_cubes)
    best, best_cost = list(cur), (est_cost(cur), len(cur))
    for _ in range(max_rounds):
        if time.perf_counter() - t0 > time_budget_s:
            break
        cur_cost = (est_cost(cur), len(cur))
        improved = False
        neutral: list[list[str]] = []
        pairs = [(i, j) for i in range(len(cur)) for j in range(i + 1, len(cur))]
        rng.shuffle(pairs)
        for i, j in pairs:
            for c1, c2 in _exorlinks(cur[i], cur[j]):
                cand = esop_merge([c for t, c in enumerate(cur) if t not in (i, j)] + [c1, c2])
                cc = (est_cost(cand), len(cand))
                if cc < cur_cost:
                    cur, improved = cand, True
                    break
                if cc == cur_cost and len(neutral) < 16:
                    neutral.append(cand)
            if improved or time.perf_counter() - t0 > time_budget_s:
                break
        if not improved:
            if not neutral:
                break
            cur = rng.choice(neutral)
        if (est_cost(cur), len(cur)) < best_cost:
            best, best_cost = list(cur), (est_cost(cur), len(cur))
    return best


def dsop_from_cover(cover: Sequence[str], *, seed: int = SEED, tries: int = 8) -> list[str]:
    """Disjoint cover from an SOP cover by disjoint-sharp, over a few cube orders."""
    rng = random.Random(seed)
    orders = [sorted(cover, key=literals), sorted(cover, key=literals, reverse=True)]
    for _ in range(max(0, tries - 2)):
        o = list(cover)
        rng.shuffle(o)
        orders.append(o)
    best: list[str] | None = None
    for order in orders:
        res: list[str] = []
        for c in order:
            pieces = [c]
            for d in res:
                pieces = [p for piece in pieces for p in disjoint_sharp(piece, d)]
            res.extend(pieces)
        res = _merge_disjoint(res)
        if best is None or (est_cost(res), len(res)) < (est_cost(best), len(best)):
            best = res
    return best or []


def _merge_disjoint(cubes: list[str]) -> list[str]:
    """Merge pairs that differ in exactly one position holding 0 vs 1 (keeps disjointness)."""
    cur = list(cubes)
    changed = True
    while changed:
        changed = False
        for i in range(len(cur)):
            for j in range(i + 1, len(cur)):
                a, b = cur[i], cur[j]
                diff = [k for k in range(len(a)) if a[k] != b[k]]
                if len(diff) == 1 and {a[diff[0]], b[diff[0]]} == {"0", "1"}:
                    k = diff[0]
                    cur = [c for t, c in enumerate(cur) if t not in (i, j)] + [a[:k] + "-" + a[k + 1:]]
                    changed = True
                    break
            if changed:
                break
    return sorted(cur)


def sop_inclusion_exclusion(cover: Sequence[str], *, cap: int = 4096) -> list[str] | None:
    """OR of cubes as an XOR of cubes: f OR c = f XOR c XOR (f AND c), applied cube by cube,
    with equal pairs cancelled mod 2.  None if the term list exceeds ``cap``."""
    terms: list[str] = []
    for c in cover:
        inter = [x for x in (intersect(e, c) for e in terms) if x is not None]
        terms = _cancel(terms + [c] + inter)
        if len(terms) > cap:
            return None
    return esop_merge(terms)


def reed_muller(on_set: Iterable[int], n: int, polarity: int = 0) -> list[str]:
    """Fixed-polarity Reed-Muller ESOP.  Bit i of ``polarity`` = 1 means variable i appears
    complemented.  Positive polarity (0) is the algebraic normal form (PPRM)."""
    on = set(on_set)
    a = np.array([1 if (m ^ polarity) in on else 0 for m in range(1 << n)], dtype=np.uint8)
    for i in range(n):  # Moebius transform over GF(2)
        step = 1 << i
        a = a.reshape(-1, 2 * step)
        a[:, step:] ^= a[:, :step]
        a = a.reshape(-1)
    cubes = []
    for s in np.nonzero(a)[0]:
        s = int(s)
        cubes.append("".join(("0" if (polarity >> i) & 1 else "1") if (s >> i) & 1 else "-"
                             for i in range(n)))
    return sorted(cubes)


def best_fprm(on_set: Iterable[int], n: int) -> tuple[list[str], int]:
    on = list(on_set)
    best, best_p = None, 0
    for p in range(1 << n):
        c = reed_muller(on, n, p)
        if best is None or (est_cost(c), len(c)) < (est_cost(best), len(best)):
            best, best_p = c, p
    return best or [], best_p


# --------------------------------------------------------------------------- checks


def _equiv(a: QuantumCircuit, b: QuantumCircuit, timeout_s: float = 60.0) -> dict[str, Any]:
    """Equivalence via qtm_synth.verify if present, else MQT QCEC sequential."""
    try:
        from ..verify import check_equivalence  # type: ignore[import-not-found]
    except ImportError:
        check_equivalence = None
    t0 = time.perf_counter()
    if check_equivalence is not None:
        r = check_equivalence(a, b, timeout_s=timeout_s)
        return {"ok": bool(r.ok), "verdict": r.verdict, "engine": getattr(r, "engine", "verify"),
                "seconds": round(time.perf_counter() - t0, 4)}
    from mqt import qcec

    try:
        r = qcec.verify(a, b, parallel=False, timeout=timeout_s)
        v = r.equivalence.name
    except Exception as e:  # an exception is a FAIL
        v = f"exception: {e!r}"
    ok = v in ("equivalent", "equivalent_up_to_global_phase")
    return {"ok": ok, "verdict": v, "engine": "mqt.qcec (sequential)",
            "seconds": round(time.perf_counter() - t0, 4)}


def diag_check(qc: QuantumCircuit, on_set: Iterable[int], n: int) -> dict[str, Any]:
    """Exact numeric unitary check, global phase included: U == diag((-1)^f)."""
    from qiskit.quantum_info import Operator

    on = set(on_set)
    u = Operator(qc).data
    want = np.array([-1.0 if m in on else 1.0 for m in range(1 << n)])
    err = float(np.max(np.abs(u - np.diag(want))))
    return {"ok": err < 1e-8, "max_abs_error": err}


def check_variant(cubes: Sequence[str] | None, circuit: QuantumCircuit, lowered: QuantumCircuit,
                  on_set: Sequence[int], n: int, baseline: QuantumCircuit,
                  baseline_bitflip: QuantumCircuit | None) -> dict[str, Any]:
    """All checks for one variant; ok only if every applicable check passes."""
    checks: dict[str, Any] = {}
    on = set(on_set)
    if cubes is not None:
        tt = truth_table_xor(cubes, n)
        wrong = [m for m in range(1 << n) if tt[m] != (m in on)]
        checks["truth_table_xor"] = {"ok": not wrong, "wrong_minterms": wrong[:8]}
    checks["qcec_vs_baseline"] = _equiv(lowered, baseline)
    if cubes is not None and baseline_bitflip is not None:
        checks["qcec_bitflip_vs_baseline"] = _equiv(bitflip_circuit(cubes, n), baseline_bitflip)
    checks["exact_unitary"] = diag_check(lowered, on, n) if n <= 10 else {
        "ok": False, "detail": "not run above 10 qubits"}
    checks["ok"] = all(v["ok"] for v in checks.values() if isinstance(v, dict))
    return checks


# --------------------------------------------------------------------------- driver


def build_variants(on_set: Sequence[int], n: int, methods: Sequence[str] = METHODS,
                   *, seed: int = SEED) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Cube lists (or a circuit, for 'diagonal') for each requested variant."""
    on = sorted(set(on_set))
    out: dict[str, dict[str, Any]] = {}
    t0 = time.perf_counter()
    cov = minimize(on, n)
    info = {"cover": cov.to_dict(), "cover_seconds": round(time.perf_counter() - t0, 4)}
    sop = cov.cubes
    info["sop_cover_is_disjoint"] = all(intersect(a, b) is None
                                        for i, a in enumerate(sop) for b in sop[i + 1:])

    def add(name: str, fn: Callable[[], Any]) -> None:
        if name not in methods:
            return
        t = time.perf_counter()
        try:
            res = fn()
            out[name] = res if isinstance(res, dict) else {"cubes": res}
        except Exception as e:  # report, never hide
            out[name] = {"cubes": None, "error": repr(e)}
        out[name]["synth_seconds"] = round(time.perf_counter() - t, 4)

    add("minterm", lambda: [minterm_cube(m, n) for m in on])
    add("dsop", lambda: dsop_from_cover(sop, seed=seed))

    def _ie() -> dict[str, Any]:
        r = sop_inclusion_exclusion(sop)
        return {"cubes": r} if r is not None else {"cubes": None, "error": "term cap exceeded"}

    add("sop_ie", _ie)
    add("pprm", lambda: reed_muller(on, n, 0))

    def _fprm() -> dict[str, Any]:
        c, p = best_fprm(on, n)
        return {"cubes": c, "polarity": p}

    add("fprm", _fprm)

    def _esop() -> dict[str, Any]:
        seeds = {k: v["cubes"] for k, v in out.items() if v.get("cubes") is not None}
        if not seeds:
            seeds = {"minterm": [minterm_cube(m, n) for m in on]}
        best, best_from = None, None
        for k in sorted(seeds, key=lambda k: est_cost(seeds[k])):
            c = exorcism(seeds[k], seed=seed, time_budget_s=2.0)
            if best is None or (est_cost(c), len(c)) < (est_cost(best), len(best)):
                best, best_from = c, k
        return {"cubes": best, "seeded_from": best_from}

    add("esop", _esop)
    if "diagonal" in methods:
        out["diagonal"] = {"cubes": None, "circuit": diagonal_circuit(on, n), "synth_seconds": 0.0}
    return out, info


def phase_oracle(spec: Any, n: int, method: str = "auto", *, check: bool = True,
                 seed: int = SEED) -> tuple[QuantumCircuit, dict[str, Any]]:
    """Phase oracle for f, given as an ON set, bit strings, truth table or expression.

    ``method`` is "auto" (cheapest verified variant by two-qubit count after
    ``lower_basis``) or one of METHODS.  Returns the logical circuit and a report with
    every variant's cubes, costs and check verdicts.
    """
    if method != "auto" and method not in METHODS:
        raise ValueError(f"unknown oracle method {method!r}; choose auto or one of {METHODS}")
    on = parse_function(spec, n)
    wanted = METHODS if method == "auto" else tuple({"minterm", method})
    variants, info = build_variants(on, n, wanted, seed=seed)
    baseline = phase_circuit([minterm_cube(m, n) for m in on], n, "oracle_minterm")
    baseline_bf = bitflip_circuit([minterm_cube(m, n) for m in on], n) if check else None
    base_2q = two_qubit_count(lower_basis(baseline))
    rows: dict[str, Any] = {}
    circuits: dict[str, QuantumCircuit] = {}
    for name, v in variants.items():
        cubes = v.get("cubes")
        if "circuit" in v:
            qc = v["circuit"]
        elif cubes is None:
            rows[name] = {"ok": False, "error": v.get("error", "no cubes")}
            continue
        else:
            qc = phase_circuit(cubes, n, f"oracle_{name}")
        low = lower_basis(qc)
        row: dict[str, Any] = {
            "cubes": cubes, "n_cubes": None if cubes is None else len(cubes),
            "literals": None if cubes is None else sum(literals(c) for c in cubes),
            "two_qubit": two_qubit_count(low), "depth": low.depth(),
            "est_two_qubit": None if cubes is None else est_cost(cubes),
            "synth_seconds": v.get("synth_seconds"),
        }
        for k in ("polarity", "seeded_from"):
            if k in v:
                row[k] = v[k]
        if check:
            row["checks"] = check_variant(cubes, qc, low, on, n, baseline, baseline_bf)
            row["ok"] = row["checks"]["ok"]
        else:
            row["ok"] = None
        rows[name] = row
        # DiagonalGate's definition holds a generic Instruction that the OpenQASM 3 exporter
        # rejects, so the diagonal variant is handed on in its checked basis-gate form.
        circuits[name] = low if name == "diagonal" else qc
    eligible = [k for k, r in rows.items() if "two_qubit" in r and (r["ok"] or not check)]
    if method != "auto":
        eligible = [k for k in eligible if k == method]
    if not eligible:
        raise RuntimeError(f"no oracle variant passed its checks: "
                           f"{ {k: r.get('ok') for k, r in rows.items()} }")
    order = list(METHODS)
    choice = min(eligible, key=lambda k: (rows[k]["two_qubit"], rows[k]["depth"], order.index(k)))
    report = {
        "n": n, "on_set": on, "method_requested": method, "method": choice,
        "baseline_two_qubit": base_2q, "two_qubit": rows[choice]["two_qubit"],
        "transpile": {"basis": BASIS, "optimization_level": OPT_LEVEL, "seed": SEED,
                      "coupling_map": None, "qubits_initially_zero": False},
        "variants": rows, "cover": info["cover"],
        "sop_cover_is_disjoint": info["sop_cover_is_disjoint"],
        "bit_order": "minterm bit i = qubit i; cube character i = qubit i",
        "ok": rows[choice]["ok"],
    }
    return circuits[choice], report
