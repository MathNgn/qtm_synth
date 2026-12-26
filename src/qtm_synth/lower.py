"""Staged lowering to a superconducting-style target, with a check after every stage.

Stages
------
synthesis   logical circuit -> basis gates (rz, sx, x, cx), all-to-all, with the
            requested optimization level.
[plugins]   optional logical-level optimizers (for example "zx", PyZX).
mapping     placement and routing onto the target coupling graph.
cleanup     one more optimization round on the fixed layout; kept only if it
            does not make the two-qubit count worse.

After each stage the output is compared with the stage input by the
equivalence checker.  At the end the final circuit is compared with the
original logical circuit.  A stage whose check is not positive stops the
lowering: the result is not ok and no later stage runs.

Wire bookkeeping.  A stage may move qubits around: logical qubit q starts on
wire initial[q] and ends on wire final[q].  For checking we build a second
copy of the stage output with the output permutation undone, and we embed the
stage input on the wires given by initial.  The circuit we hand back is the
real one, without the extra swaps.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

import networkx as nx
from qiskit import QuantumCircuit, transpile
from qiskit.transpiler import CouplingMap

from .verify import check_by_matrix, check_by_stimuli, check_equivalence, circuit_sha256, plain

BASIS = ("rz", "sx", "x", "cx")
TWO_QUBIT = ("cx", "cz", "ecr", "swap", "rzz", "cp", "ch", "cy", "crz", "crx", "cry", "iswap", "rxx", "ryy")


# Qiskit's transpile() assumes by default that every qubit starts in |0>, and its
# high-level synthesis may then borrow an idle wire as a clean ancilla.  The
# result is right from |0...0> and wrong as a unitary.  We check full unitary
# equivalence, so we switch that assumption off in every stage.
_UNITARY = {"qubits_initially_zero": False}


# ------------------------------------------------------------------ targets
def _bfs_subgraph(g: nx.Graph, n: int, start: Any) -> list[tuple[int, int]]:
    order = [start] + [v for _, v in nx.bfs_edges(g, start)]
    keep = order[:n]
    index = {v: i for i, v in enumerate(keep)}
    return sorted((min(index[a], index[b]), max(index[a], index[b])) for a, b in g.subgraph(keep).edges())


def target_edges(name: str, n: int) -> list[tuple[int, int]]:
    """Undirected coupling edges of a connected n-qubit piece of the named lattice."""
    if n < 1:
        raise ValueError("need at least one qubit")
    if n == 1:
        return []
    if name == "line":
        return [(i, i + 1) for i in range(n - 1)]
    if name == "full":
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    if name == "grid":
        side = 1
        while side * side < n:
            side += 1
        g = nx.convert_node_labels_to_integers(nx.grid_2d_graph(side, side), ordering="sorted")
        return _bfs_subgraph(g, n, 0)
    if name == "heavy_hex":
        d = 3
        while True:
            cm = CouplingMap.from_heavy_hex(d)
            if cm.size() >= n:
                break
            d += 2
        g = nx.Graph()
        g.add_edges_from(cm.get_edges())
        # Start from a degree-3 site so small pieces still show the heavy-hex branching.
        start = min(v for v in g.nodes if g.degree(v) == max(dict(g.degree).values()))
        return _bfs_subgraph(g, n, start)
    raise ValueError(f"unknown target {name!r}")


def coupling_map(name: str, n: int) -> CouplingMap | None:
    edges = target_edges(name, n)
    if not edges:
        return None
    cm = CouplingMap([list(e) for e in edges] + [[b, a] for a, b in edges])
    return cm


# ------------------------------------------------------------------ metrics
def metrics(circuit: QuantumCircuit) -> dict[str, Any]:
    ops = {k: int(v) for k, v in circuit.count_ops().items() if k != "barrier"}
    two = sum(1 for i in circuit.data if len(i.qubits) == 2 and i.operation.name != "barrier")
    multi = sum(1 for i in circuit.data if len(i.qubits) > 2 and i.operation.name != "barrier")
    return {
        "qubits": circuit.num_qubits,
        "gates": int(sum(ops.values())),
        "two_qubit_gates": int(two),
        "multi_qubit_gates": int(multi),
        "depth": int(circuit.depth(lambda i: i.operation.name != "barrier")),
        "two_qubit_depth": int(circuit.depth(lambda i: len(i.qubits) >= 2 and i.operation.name != "barrier")),
        "ops": dict(sorted(ops.items())),
    }


# ------------------------------------------------------------------ wire maps
def _index_layouts(c: QuantumCircuit) -> tuple[list[int], list[int]]:
    """(initial, final): input wire k of the stage starts on initial[k] and ends on final[k]."""
    width = c.num_qubits
    if c.layout is None:
        ident = list(range(width))
        return ident, ident
    init = list(c.layout.initial_index_layout(filter_ancillas=False))
    fin = list(c.layout.final_index_layout(filter_ancillas=False))
    if sorted(init) != list(range(width)) or sorted(fin) != list(range(width)):
        raise RuntimeError("transpiler layout is not a permutation of the output wires")
    return init, fin


def undo_permutation(c: QuantumCircuit, initial: list[int], final: list[int]) -> QuantumCircuit:
    """Copy of `c` followed by swaps that bring whatever ends on final[k] back to initial[k]."""
    out = plain(c)
    where = list(final)  # where[k]: wire that currently holds input wire k's state
    for k in range(len(where)):
        src, dst = where[k], initial[k]
        if src == dst:
            continue
        out.swap(src, dst)
        for j in range(len(where)):
            if where[j] == dst:
                where[j] = src
                break
        where[k] = dst
    return out


def embed(c: QuantumCircuit, initial: list[int], width: int) -> QuantumCircuit:
    """Put input wire k of `c` on wire initial[k] of a `width`-qubit circuit."""
    out = QuantumCircuit(width)
    out.compose(plain(c), [initial[k] for k in range(c.num_qubits)], inplace=True)
    return out


# ------------------------------------------------------------------ result
@dataclass
class LoweredResult:
    circuit: QuantumCircuit
    ok: bool
    stages: list[dict[str, Any]] = field(default_factory=list)
    end_to_end: dict[str, Any] = field(default_factory=dict)
    layout: dict[str, list[int]] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    target: dict[str, Any] = field(default_factory=dict)
    stage_circuits: list[tuple[str, QuantumCircuit]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "target": self.target,
            "stages": self.stages,
            "end_to_end": self.end_to_end,
            "layout": self.layout,
            "metrics": self.metrics,
            "failures": self.failures,
        }


def _zx_pass(c: QuantumCircuit, seed: int) -> QuantumCircuit:
    """Logical-level ZX-calculus simplification with PyZX, then back to the basis."""
    import pyzx as zx
    from qiskit import qasm2

    src = transpile(c, basis_gates=["rz", "h", "cx", "x", "sx"], optimization_level=0, seed_transpiler=seed, **_UNITARY)
    g = zx.Circuit.from_qasm(qasm2.dumps(src)).to_graph()
    zx.full_reduce(g, quiet=True)
    out = zx.extract_circuit(g.copy()).to_basic_gates()
    back = QuantumCircuit.from_qasm_str(out.to_qasm())
    return transpile(back, basis_gates=list(BASIS), optimization_level=1, seed_transpiler=seed, **_UNITARY)


PLUGINS: dict[str, Callable[[QuantumCircuit, int], QuantumCircuit]] = {"zx": _zx_pass}


def lower_circuit(
    circuit: QuantumCircuit,
    *,
    target: str = "line",
    opt_level: int = 2,
    seed: int = 7,
    passes: tuple[str, ...] = (),
    timeout_s: float = 120.0,
    cross_check_max_qubits: int = 8,
    initial_layout: list[int] | None = None,
    stimuli: int = 4,
    _tamper: Callable[[str, QuantumCircuit], QuantumCircuit] | None = None,
) -> LoweredResult:
    """Lower `circuit` to basis gates on the target graph, checking every stage.

    `initial_layout[k]` fixes the wire on which logical qubit k starts; by
    default the transpiler chooses.

    `_tamper(stage_name, circuit)` is for tests: it lets a test corrupt a
    stage output to confirm that the check rejects it.
    """
    if circuit.num_clbits or any(i.operation.name in ("measure", "reset") for i in circuit.data):
        raise ValueError("lower_circuit takes a unitary circuit: no measurement, no reset")
    n = circuit.num_qubits
    original = plain(circuit)
    edges = target_edges(target, n)
    cm = coupling_map(target, n)
    res = LoweredResult(
        circuit=original,
        ok=False,
        target={"name": target, "qubits": n, "edges": [list(e) for e in edges], "basis_gates": list(BASIS)},
    )
    # init[k], fin[k]: where original logical qubit k starts and ends in `cur`.
    init, fin = list(range(n)), list(range(n))
    cur = original
    res.stage_circuits.append(("logical", original))

    def run_stage(name: str, description: str, fn: Callable[[QuantumCircuit], QuantumCircuit],
                  keep_if: Callable[[QuantumCircuit, QuantumCircuit], bool] | None = None) -> bool:
        nonlocal cur, init, fin
        t0 = time.perf_counter()
        try:
            out = fn(cur)
        except Exception as e:
            res.stages.append({"name": name, "description": description, "ok": False,
                               "error": f"{type(e).__name__}: {e}"})
            res.failures.append(f"stage {name} raised {type(e).__name__}: {e}")
            return False
        build_s = time.perf_counter() - t0
        if _tamper is not None:
            out = _tamper(name, out)
        i2, f2 = _index_layouts(out)
        out_plain = plain(out)
        ref = embed(cur, i2, out_plain.num_qubits)
        cand = undo_permutation(out_plain, i2, f2)
        chk = check_equivalence(ref, cand, timeout_s=timeout_s)
        record: dict[str, Any] = {
            "name": name,
            "description": description,
            "ok": chk.ok,
            "seconds_transform": round(build_s, 6),
            "input_sha256": circuit_sha256(cur),
            "output_sha256": circuit_sha256(out_plain),
            "wire_map": {"initial": i2, "final": f2},
            "metrics_in": metrics(cur),
            "metrics_out": metrics(out_plain),
            "check": chk.to_dict(),
            "kept": True,
        }
        if not chk.ok:
            res.stages.append(record)
            res.failures.append(f"stage {name}: checker verdict {chk.verdict}")
            return False
        if keep_if is not None and not keep_if(cur, out_plain):
            record["kept"] = False
            record["note"] = "checked and equivalent, but not better; the stage input is kept"
            res.stages.append(record)
            return True
        init = [i2[w] for w in init]
        fin = [f2[w] for w in fin]
        cur = out_plain
        res.stages.append(record)
        res.stage_circuits.append((name, out_plain))
        return True

    ok = run_stage(
        "synthesis",
        f"translate to basis gates {list(BASIS)} with all-to-all connectivity, optimization level {opt_level}",
        lambda c: transpile(c, basis_gates=list(BASIS), optimization_level=opt_level, seed_transpiler=seed, **_UNITARY),
    )
    for p in passes:
        if not ok:
            break
        if p not in PLUGINS:
            raise ValueError(f"unknown pass {p!r}; known: {sorted(PLUGINS)}")
        ok = run_stage(
            p,
            f"logical-level optimizer plugin {p!r}; kept only if the two-qubit count does not go up",
            lambda c, p=p: PLUGINS[p](c, seed),
            keep_if=lambda a, b: metrics(b)["two_qubit_gates"] <= metrics(a)["two_qubit_gates"],
        )
    if ok and cm is not None:
        ok = run_stage(
            "mapping",
            f"place and route on the {target!r} coupling graph ({len(edges)} edges), optimization level {opt_level}",
            lambda c: transpile(c, basis_gates=list(BASIS), coupling_map=cm, optimization_level=opt_level,
                                initial_layout=initial_layout, seed_transpiler=seed, **_UNITARY),
        )
    elif ok and initial_layout is not None and list(initial_layout) != list(range(n)):
        raise ValueError("initial_layout needs a target with at least two qubits")
    if ok and cm is not None and opt_level >= 1:
        ok = run_stage(
            "cleanup",
            "one more optimization round on the fixed layout; kept only if the two-qubit count goes down",
            lambda c: transpile(c, basis_gates=list(BASIS), coupling_map=cm, optimization_level=opt_level,
                                initial_layout=list(range(c.num_qubits)), seed_transpiler=seed, **_UNITARY),
            keep_if=lambda a, b: metrics(b)["two_qubit_gates"] < metrics(a)["two_qubit_gates"],
        )

    res.circuit = cur
    res.layout = {"initial": init, "final": fin}
    res.metrics = {"logical": metrics(original), "lowered": metrics(cur)}
    if ok:
        ref = embed(original, init, cur.num_qubits)
        cand = undo_permutation(cur, init, fin)
        e2e = check_equivalence(ref, cand, timeout_s=timeout_s)
        res.end_to_end = {"mode": "whole", "check": e2e.to_dict(),
                          "cross_check": check_by_matrix(ref, cand, max_qubits=cross_check_max_qubits),
                          "stimuli_check": check_by_stimuli(ref, cand, count=stimuli, seed=seed)}
        if not e2e.ok:
            res.failures.append(f"end to end: checker verdict {e2e.verdict}")
        if res.end_to_end["stimuli_check"]["ok"] is False:
            res.failures.append("end to end: the random-stimuli simulation disagrees with the equivalence checker")
        if res.end_to_end["cross_check"]["ok"] is False:
            res.failures.append("end to end: the matrix cross-check disagrees with the equivalence checker")
        if cm is not None:
            allowed = {tuple(e) for e in edges} | {(b, a) for a, b in edges}
            bad = [i for i in cur.data if len(i.qubits) == 2
                   and (cur.find_bit(i.qubits[0]).index, cur.find_bit(i.qubits[1]).index) not in allowed]
            if bad:
                res.failures.append(f"{len(bad)} two-qubit gates are not on a coupling edge")
        off_basis = sorted({i.operation.name for i in cur.data} - set(BASIS))
        if off_basis:
            res.failures.append(f"gates outside the basis: {off_basis}")
    res.ok = ok and not res.failures
    return res


# ------------------------------------------------------------------ block by block
def choose_layout(circuit: QuantumCircuit, target: str, seed: int = 7) -> list[int]:
    """A starting placement for block-by-block lowering.

    This is only a choice of where each logical qubit starts.  Any permutation
    is a valid choice, so the result needs no certificate.
    """
    n = circuit.num_qubits
    cm = coupling_map(target, n)
    if cm is None:
        return list(range(n))
    out = transpile(circuit, basis_gates=list(BASIS), coupling_map=cm, optimization_level=1,
                    seed_transpiler=seed, **_UNITARY)
    return list(out.layout.initial_index_layout(filter_ancillas=False))[:n]


def lower_blocks(
    blocks: list[tuple[str, QuantumCircuit]],
    *,
    target: str = "line",
    opt_level: int = 2,
    seed: int = 7,
    passes: tuple[str, ...] = (),
    timeout_s: float = 120.0,
    initial_layout: list[int] | None = None,
    stimuli: int = 4,
    whole_attempt_s: float = 0.0,
    _tamper: Callable[[str, QuantumCircuit], QuantumCircuit] | None = None,
) -> LoweredResult:
    """Lower a circuit given as a sequence of blocks, one block at a time.

    Every block is a circuit on the full register.  Block i is lowered starting
    from the placement in which block i-1 ended, and is checked on its own by
    the equivalence checker.  The lowered circuit is the concatenation of the
    lowered blocks.  If every block is equivalent to its lowering, the
    concatenations are equivalent: that step is a one-line argument about
    products of unitaries, and it is the only step the checker does not see.

    The checker never looks at the whole circuit here.  As a guard on the
    bookkeeping we still simulate the whole logical and the whole lowered
    circuit on a few random product-state inputs and compare the outputs.
    `whole_attempt_s > 0` also tries the whole-circuit check within that many
    seconds and records what came back; only a "not equivalent" there fails.
    """
    if not blocks:
        raise ValueError("no blocks")
    n = blocks[0][1].num_qubits
    if any(b.num_qubits != n for _, b in blocks):
        raise ValueError("every block must be a circuit on the full register")
    logical = QuantumCircuit(n)
    for _, b in blocks:
        logical.compose(plain(b), range(n), inplace=True)
    edges = target_edges(target, n)
    start = list(initial_layout) if initial_layout is not None else choose_layout(logical, target, seed)
    res = LoweredResult(
        circuit=logical, ok=False,
        target={"name": target, "qubits": n, "edges": [list(e) for e in edges], "basis_gates": list(BASIS)},
    )
    res.stage_circuits.append(("logical", logical))
    pos = list(start)
    total = QuantumCircuit(n)
    ok = True
    for k, (name, b) in enumerate(blocks):
        tam = (lambda stage, c, name=name: _tamper(f"{name}/{stage}", c)) if _tamper is not None else None
        r = lower_circuit(b, target=target, opt_level=opt_level, seed=seed, passes=passes, timeout_s=timeout_s,
                          initial_layout=pos if len(edges) else None, stimuli=0, cross_check_max_qubits=0, _tamper=tam)
        chk = r.end_to_end.get("check", {})
        record: dict[str, Any] = {
            "name": f"block {k}: {name}",
            "description": f"block {k} of {len(blocks)}, lowered from the placement where the previous block ended",
            "ok": r.ok,
            "kept": True,
            "input_sha256": circuit_sha256(plain(b)),
            "output_sha256": circuit_sha256(r.circuit),
            "wire_map": dict(r.layout),
            "metrics_in": metrics(plain(b)),
            "metrics_out": metrics(r.circuit),
            "check": chk or {"verdict": "not_run", "ok": False, "seconds": 0.0},
            "stages": r.stages,
            "checks_run": sum(1 for s in r.stages if "check" in s) + (1 if chk else 0),
        }
        res.stages.append(record)
        if not r.ok:
            res.failures += [f"block {k} ({name}): {f}" for f in r.failures] or [f"block {k} ({name}) failed"]
            ok = False
            break
        if r.layout["initial"] != pos:
            res.failures.append(f"block {k} ({name}): the transpiler did not honour the starting placement")
            ok = False
            break
        total.compose(r.circuit, range(n), inplace=True)
        res.stage_circuits.append((f"block{k:02d}_in", plain(b)))
        res.stage_circuits.append((f"block{k:02d}", r.circuit))
        pos = list(r.layout["final"])
    res.layout = {"initial": start, "final": pos}
    res.metrics = {"logical": metrics(logical), "lowered": metrics(total)}
    if ok:
        res.circuit = total
        ref = embed(logical, start, n)
        cand = undo_permutation(total, start, pos)
        res.end_to_end = {
            "mode": "blocks",
            "check": {"verdict": "composed_from_block_certificates", "ok": True, "seconds": 0.0,
                      "engine": "composition of per-block verdicts", "blocks": len(blocks)},
            "cross_check": check_by_matrix(ref, cand, max_qubits=8),
            "stimuli_check": check_by_stimuli(ref, cand, count=stimuli, seed=seed),
        }
        if res.end_to_end["cross_check"]["ok"] is False:
            res.failures.append("end to end: the matrix cross-check disagrees with the block certificates")
        if res.end_to_end["stimuli_check"]["ok"] is False:
            res.failures.append("end to end: the random-stimuli simulation disagrees with the block certificates")
        if whole_attempt_s > 0:
            whole = check_equivalence(ref, cand, timeout_s=whole_attempt_s)
            res.end_to_end["whole_circuit_attempt"] = whole.to_dict()
            if whole.verdict == "not_equivalent":
                res.failures.append("end to end: the whole-circuit check says not equivalent")
        if edges:
            allowed = {tuple(e) for e in edges} | {(b2, a) for a, b2 in edges}
            bad = [i for i in total.data if len(i.qubits) == 2
                   and (total.find_bit(i.qubits[0]).index, total.find_bit(i.qubits[1]).index) not in allowed]
            if bad:
                res.failures.append(f"{len(bad)} two-qubit gates are not on a coupling edge")
        off_basis = sorted({i.operation.name for i in total.data} - set(BASIS))
        if off_basis:
            res.failures.append(f"gates outside the basis: {off_basis}")
    res.ok = ok and not res.failures
    return res
