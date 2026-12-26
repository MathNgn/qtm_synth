# Copyright 2026 Alan J. Coppola
# SPDX-License-Identifier: Apache-2.0
"""Run the MQT Bench suite through qtm_synth certified lowering, baseline, mutation, and parallel QCEC checks.

Run this script in the environment where the package is installed,
which has ``qiskit``, ``mqt.qcec``, and ``qtm_synth`` installed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import random
import statistics
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import mqt.qcec as qcec
import qiskit
import qiskit.qasm2
from qiskit import QuantumCircuit, transpile
from qiskit.transpiler import CouplingMap

DEFAULT_CIRCUITS_DIR = Path(__file__).resolve().parent / "circuits"
DEFAULT_RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
DEFAULT_TARGETS: tuple[str, ...] = ("line", "grid", "heavy_hex")
DEFAULT_OPT_LEVELS: tuple[int, ...] = (0, 1, 2, 3)
DEFAULT_SEED = 7
DEFAULT_TIMEOUT_S = 10.0
DEFAULT_CROSS_CHECK_MAX_QUBITS = 8
BASIS_GATES: tuple[str, ...] = ("rz", "sx", "x", "cx")
FAULT_TYPES: tuple[str, ...] = ("extra_x", "extra_small_rz", "dropped_gate", "swapped_cx")

POSITIVE_VERDICTS: frozenset[str] = frozenset(
    {
        "equivalent",
        "equivalent_up_to_global_phase",
        "equivalent_up_to_phase",
    }
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest(circuits_dir: Path, *, verify_hashes: bool = True) -> dict[str, Any]:
    """Load manifest.json and optionally verify SHA-256 hashes of all QASM files."""
    manifest_path = circuits_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if verify_hashes:
        for entry in manifest["circuits"]:
            qasm_path = circuits_dir / entry["file"]
            if not qasm_path.exists():
                raise FileNotFoundError(f"Missing circuit file listed in manifest: {qasm_path}")
            actual = _sha256_file(qasm_path)
            if actual != entry["sha256"]:
                raise ValueError(
                    f"SHA-256 mismatch for {entry['file']}: manifest={entry['sha256']} actual={actual}"
                )
    return manifest


def load_and_strip_qasm(qasm_path: Path) -> tuple[QuantumCircuit, dict[str, int]]:
    """Load an OpenQASM 2 file and strip measurements, barriers, resets, and clbits."""
    raw = qiskit.qasm2.load(
        str(qasm_path),
        custom_instructions=qiskit.qasm2.LEGACY_CUSTOM_INSTRUCTIONS,
    )
    stripped_info = {
        "stripped_measurements": 0,
        "stripped_barriers": 0,
        "stripped_resets": 0,
        "original_num_clbits": int(raw.num_clbits),
    }

    unitary = QuantumCircuit(raw.num_qubits, name=raw.name)
    qubit_map = {q: unitary.qubits[i] for i, q in enumerate(raw.qubits)}

    for inst in raw.data:
        op_name = inst.operation.name
        if op_name == "measure":
            stripped_info["stripped_measurements"] += 1
            continue
        if op_name == "barrier":
            stripped_info["stripped_barriers"] += 1
            continue
        if op_name == "reset":
            stripped_info["stripped_resets"] += 1
            continue
        mapped_qubits = [qubit_map[q] for q in inst.qubits]
        unitary.append(inst.operation, mapped_qubits, [])

    return unitary, stripped_info


def circuit_metrics(qc: QuantumCircuit) -> dict[str, int]:
    """Compute depth, two-qubit gate count, and multi-qubit (>2q) gate count."""
    two_q = 0
    multi_q = 0
    total_gates = 0
    for inst in qc.data:
        if inst.operation.name in {"barrier", "measure", "reset", "delay"}:
            continue
        total_gates += 1
        n = len(inst.qubits)
        if n == 2:
            two_q += 1
        elif n > 2:
            multi_q += 1
    return {
        "qubits": int(qc.num_qubits),
        "depth": int(qc.depth(lambda i: i.operation.name != "barrier")),
        "two_qubit_gates": two_q,
        "multi_qubit_gates": multi_q,
        "total_gates": total_gates,
    }


def _connected_subgraph(cm: CouplingMap, num_qubits: int) -> CouplingMap:
    """Extract a deterministic connected BFS subgraph of ``num_qubits`` nodes."""
    if cm.size() <= num_qubits:
        return cm
    adj: dict[int, list[int]] = {i: [] for i in range(cm.size())}
    for u, v in cm.get_edges():
        adj[u].append(v)
        adj[v].append(u)
    for u in adj:
        adj[u] = sorted(set(adj[u]))

    visited: list[int] = []
    seen: set[int] = {0}
    queue: deque[int] = deque([0])
    while queue and len(visited) < num_qubits:
        node = queue.popleft()
        visited.append(node)
        for nxt in adj[node]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)

    remap = {old: idx for idx, old in enumerate(visited)}
    edges = [
        (remap[u], remap[v])
        for u, v in cm.get_edges()
        if u in remap and v in remap
    ]
    return CouplingMap(edges)


def build_coupling_map(target: str, num_qubits: int) -> CouplingMap:
    """Build a width-matched CouplingMap for line, grid, heavy_hex, or full."""
    try:
        from qtm_synth.lower import coupling_map as qtm_coupling_map

        cm = qtm_coupling_map(target, num_qubits)
        if cm is not None:
            return cm
    except ImportError:
        pass
    if target == "line":
        return CouplingMap.from_line(num_qubits, bidirectional=True)
    if target == "grid":
        rows = max(1, int(math.isqrt(num_qubits)))
        cols = math.ceil(num_qubits / rows)
        return _connected_subgraph(CouplingMap.from_grid(rows, cols, bidirectional=True), num_qubits)
    if target == "heavy_hex":
        d = 3
        while (5 * d * d - 2 * d - 1) < num_qubits:
            d += 2
        return _connected_subgraph(CouplingMap.from_heavy_hex(d, bidirectional=True), num_qubits)
    if target == "full":
        return CouplingMap.from_full(num_qubits)
    raise ValueError(f"Unknown target topology: {target}")


def verify_equivalence(
    circ_a: QuantumCircuit,
    circ_b: QuantumCircuit,
    *,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Check equivalence using qtm_synth.verify when available, else sequential MQT QCEC."""
    try:
        from qtm_synth.verify import check_equivalence

        res = check_equivalence(circ_a, circ_b, timeout_s=timeout_s)
        verdict = str(res.verdict)
        ok = bool(res.ok) and verdict in POSITIVE_VERDICTS
        return {
            "ok": ok,
            "verdict": verdict,
            "engine": str(res.engine),
            "seconds": float(res.seconds),
        }
    except ImportError:
        pass

    t0 = time.perf_counter()
    try:
        res = qcec.verify(circ_a, circ_b, parallel=False, timeout=timeout_s)
        elapsed = time.perf_counter() - t0
        verdict = str(res.equivalence.name)
        ok = verdict in POSITIVE_VERDICTS
        return {
            "ok": ok,
            "verdict": verdict,
            "engine": "mqt.qcec.sequential",
            "seconds": elapsed,
        }
    except Exception as exc:  # noqa: BLE001
        elapsed = time.perf_counter() - t0
        return {
            "ok": False,
            "verdict": f"exception:{type(exc).__name__}",
            "engine": "mqt.qcec.sequential",
            "seconds": elapsed,
            "error": str(exc),
        }


def _run_qiskit_baseline(
    circuit: QuantumCircuit,
    *,
    target: str,
    opt_level: int,
    seed: int,
) -> dict[str, Any]:
    """Plain Qiskit transpile baseline without equivalence certification."""
    cm = build_coupling_map(target, circuit.num_qubits)
    t0 = time.perf_counter()
    lowered = transpile(
        circuit,
        coupling_map=cm,
        basis_gates=list(BASIS_GATES),
        optimization_level=opt_level,
        seed_transpiler=seed,
    )
    elapsed = time.perf_counter() - t0
    m = circuit_metrics(lowered)
    return {
        "seconds": elapsed,
        "depth": m["depth"],
        "two_qubit_gates": m["two_qubit_gates"],
    }


def _run_certified_lowering(
    circuit: QuantumCircuit,
    *,
    target: str,
    opt_level: int,
    seed: int,
    timeout_s: float,
    cross_check_max_qubits: int = DEFAULT_CROSS_CHECK_MAX_QUBITS,
) -> tuple[dict[str, Any], QuantumCircuit | None, tuple[QuantumCircuit, QuantumCircuit] | None]:
    """Lower and certify via qtm_synth.lower, separating transform, QCEC, and matrix cross-check time."""
    from qtm_synth.lower import embed, lower_circuit, undo_permutation
    from qtm_synth.verify import check_by_matrix, plain

    t0 = time.perf_counter()
    res = lower_circuit(
        circuit,
        target=target,
        opt_level=opt_level,
        seed=seed,
        timeout_s=timeout_s,
        cross_check_max_qubits=0,  # timed separately below
    )
    total_s = time.perf_counter() - t0

    stage_records: list[dict[str, Any]] = []
    qcec_s = 0.0
    transform_s = 0.0
    all_stages_ok = True
    for idx, st in enumerate(res.stages):
        cert = st.get("check", {}) if isinstance(st, dict) else {}
        verdict = str(cert.get("verdict", "error" if "error" in st else "unknown"))
        st_ok = bool(cert.get("ok", False)) and verdict in POSITIVE_VERDICTS
        st_verify_s = float(cert.get("seconds", 0.0))
        st_transform_s = float(st.get("seconds_transform", 0.0))
        qcec_s += st_verify_s
        transform_s += st_transform_s
        if not st_ok:
            all_stages_ok = False
        stage_records.append(
            {
                "stage": str(st.get("name", f"stage_{idx}")),
                "ok": st_ok,
                "verdict": verdict,
                "transform_seconds": st_transform_s,
                "verify_seconds": st_verify_s,
                "kept": bool(st.get("kept", True)),
            }
        )

    e2e_pair: tuple[QuantumCircuit, QuantumCircuit] | None = None
    e2e_verdict: str | None = None
    e2e_check = res.end_to_end.get("check") if isinstance(res.end_to_end, dict) else None
    if isinstance(e2e_check, dict):
        e2e_verdict = str(e2e_check.get("verdict", "unknown"))
        e2e_ok = bool(e2e_check.get("ok", False)) and e2e_verdict in POSITIVE_VERDICTS
        e2e_s = float(e2e_check.get("seconds", 0.0))
        qcec_s += e2e_s
        if not e2e_ok:
            all_stages_ok = False
        stage_records.append(
            {
                "stage": "end_to_end",
                "ok": e2e_ok,
                "verdict": e2e_verdict,
                "transform_seconds": 0.0,
                "verify_seconds": e2e_s,
                "kept": True,
            }
        )
        init = res.layout["initial"]
        fin = res.layout["final"]
        ref = embed(plain(circuit), init, res.circuit.num_qubits)
        cand = undo_permutation(res.circuit, init, fin)
        e2e_pair = (ref, cand)

    matrix_s = 0.0
    matrix_ok: bool | None = None
    if e2e_pair is not None and circuit.num_qubits <= cross_check_max_qubits:
        tm0 = time.perf_counter()
        cc = check_by_matrix(e2e_pair[0], e2e_pair[1], max_qubits=cross_check_max_qubits)
        matrix_s = time.perf_counter() - tm0
        matrix_ok = cc.get("ok")
        if matrix_ok is False:
            all_stages_ok = False

    ok = bool(res.ok) and all_stages_ok and len(stage_records) > 0
    m_after = circuit_metrics(res.circuit)
    return (
        {
            "engine": "qtm_synth.lower",
            "ok": ok,
            "status": "PASS" if ok else "FAIL",
            "transform_seconds": transform_s,
            "qcec_seconds": qcec_s,
            "matrix_crosscheck_seconds": matrix_s,
            "matrix_crosscheck_ok": matrix_ok,
            "total_seconds": total_s + matrix_s,
            "depth_after": m_after["depth"],
            "two_qubit_after": m_after["two_qubit_gates"],
            "e2e_verdict": e2e_verdict,
            "stages": stage_records,
            "failures": list(res.failures),
        },
        res.circuit,
        e2e_pair,
    )


def _apply_fault(qc: QuantumCircuit, fault_kind: str, rng: random.Random) -> tuple[QuantumCircuit, str]:
    """Inject a single seeded fault into ``qc`` while preserving layout metadata."""
    bad = qc.copy()
    n = bad.num_qubits

    if fault_kind == "extra_x":
        q = rng.randrange(n)
        bad.x(q)
        return bad, f"extra_x(q={q})"

    if fault_kind == "extra_small_rz":
        q = rng.randrange(n)
        bad.rz(1e-3, q)
        return bad, f"extra_small_rz(1e-3,q={q})"

    if fault_kind == "swapped_cx":
        cx_indices = [i for i, inst in enumerate(bad.data) if inst.operation.name == "cx"]
        if cx_indices:
            idx = rng.choice(cx_indices)
            inst = bad.data[idx]
            new_inst = inst.replace(qubits=(inst.qubits[1], inst.qubits[0]))
            bad.data[idx] = new_inst
            return bad, f"swapped_cx(idx={idx})"
        q = rng.randrange(n)
        bad.x(q)
        return bad, f"extra_x_fallback_no_cx(q={q})"

    if fault_kind == "dropped_gate":
        # Pick a non-trivial gate (avoid dropping a zero-angle rz or barrier).
        cand_indices = []
        for i, inst in enumerate(bad.data):
            name = inst.operation.name
            if name in {"barrier", "delay"}:
                continue
            if name == "rz" and inst.operation.params:
                try:
                    angle = float(inst.operation.params[0])
                    if abs(angle % (2.0 * math.pi)) < 1e-9:
                        continue
                except (TypeError, ValueError):
                    pass
            cand_indices.append(i)
        if cand_indices:
            idx = rng.choice(cand_indices)
            op_name = bad.data[idx].operation.name
            del bad.data[idx]
            return bad, f"dropped_gate({op_name},idx={idx})"
        q = rng.randrange(n)
        bad.x(q)
        return bad, f"extra_x_fallback_empty(q={q})"

    raise ValueError(f"Unknown fault kind: {fault_kind}")


def run_mutation_suite(
    circuits_dir: Path,
    selected: list[dict[str, Any]],
    *,
    targets: tuple[str, ...] = DEFAULT_TARGETS,
    opt_level: int = 2,
    seed: int = DEFAULT_SEED,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Inject one seeded single-gate fault after the mapping stage for each (circuit, target)."""
    from qtm_synth.lower import lower_circuit

    rows: list[dict[str, Any]] = []
    fault_idx = 0

    for entry in selected:
        unitary_qc, _ = load_and_strip_qasm(circuits_dir / entry["file"])
        for target in targets:
            requested_fault = FAULT_TYPES[fault_idx % len(FAULT_TYPES)]
            rng = random.Random(seed * 1000 + fault_idx)
            fault_idx += 1

            state: dict[str, Any] = {"reached_mapping": False, "fault_applied": None}

            def _tamper(stage_name: str, qc: QuantumCircuit, _rf: str = requested_fault, _rng: random.Random = rng, _st: dict[str, Any] = state) -> QuantumCircuit:
                if stage_name == "mapping":
                    _st["reached_mapping"] = True
                    mutated, desc = _apply_fault(qc, _rf, _rng)
                    _st["fault_applied"] = desc
                    return mutated
                return qc

            t0 = time.perf_counter()
            res = lower_circuit(
                unitary_qc,
                target=target,
                opt_level=opt_level,
                seed=seed,
                timeout_s=timeout_s,
                cross_check_max_qubits=0,
                _tamper=_tamper,
            )
            elapsed = time.perf_counter() - t0

            mapping_stage = next((s for s in res.stages if s.get("name") == "mapping"), None)
            mapping_verdict = (
                mapping_stage.get("check", {}).get("verdict")
                if isinstance(mapping_stage, dict)
                else None
            )
            last_verdict = (
                res.stages[-1].get("check", {}).get("verdict")
                if res.stages and isinstance(res.stages[-1], dict)
                else None
            )
            escaped = bool(res.ok) and bool(state["reached_mapping"])

            rows.append(
                {
                    "circuit_id": entry["id"],
                    "qubits": int(unitary_qc.num_qubits),
                    "target": target,
                    "opt_level": opt_level,
                    "requested_fault": requested_fault,
                    "fault_applied": state["fault_applied"],
                    "reached_mapping": bool(state["reached_mapping"]),
                    "rejected": not bool(res.ok),
                    "escaped": escaped,
                    "mapping_verdict": mapping_verdict,
                    "last_stage_verdict": last_verdict,
                    "seconds": round(elapsed, 6),
                }
            )

    reached = [r for r in rows if r["reached_mapping"]]
    escapes = [r for r in rows if r["escaped"]]
    by_fault: dict[str, dict[str, int]] = {}
    for ft in FAULT_TYPES:
        sub = [r for r in reached if r["requested_fault"] == ft]
        by_fault[ft] = {
            "tested": len(sub),
            "rejected": sum(1 for r in sub if r["rejected"]),
            "escaped": sum(1 for r in sub if r["escaped"]),
        }

    return {
        "opt_level": opt_level,
        "seed": seed,
        "summary": {
            "total_cases": len(rows),
            "reached_mapping": len(reached),
            "skipped_before_mapping": len(rows) - len(reached),
            "rejected_after_mapping": sum(1 for r in reached if r["rejected"]),
            "escapes": len(escapes),
            "by_fault": by_fault,
        },
        "escapes": escapes,
        "results": rows,
    }


def _run_parallel_qcec_check(
    ref: QuantumCircuit,
    cand: QuantumCircuit,
    *,
    seq_verdict: str,
    seq_ok: bool,
    meta: dict[str, Any],
) -> dict[str, Any]:
    """Run default parallel qcec.verify(ref, cand) with no options and compare with sequential."""
    t0 = time.perf_counter()
    try:
        res = qcec.verify(ref, cand)
        elapsed = time.perf_counter() - t0
        par_verdict = str(res.equivalence.name)
    except Exception as exc:  # noqa: BLE001
        elapsed = time.perf_counter() - t0
        par_verdict = f"exception:{type(exc).__name__}"

    par_ok = par_verdict in POSITIVE_VERDICTS
    return {
        **meta,
        "seq_verdict": seq_verdict,
        "seq_ok": seq_ok,
        "par_verdict": par_verdict,
        "par_ok": par_ok,
        "par_no_information": par_verdict == "no_information",
        "disagrees": par_ok != seq_ok,
        "par_seconds": round(elapsed, 6),
    }


def _median(vals: list[float]) -> float | None:
    return round(statistics.median(vals), 4) if vals else None


def _max_or_none(vals: list[float]) -> float | None:
    return round(max(vals), 4) if vals else None


def run_benchmarks(
    *,
    circuits_dir: Path = DEFAULT_CIRCUITS_DIR,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    targets: tuple[str, ...] = DEFAULT_TARGETS,
    opt_levels: tuple[int, ...] = DEFAULT_OPT_LEVELS,
    circuit_ids: list[str] | None = None,
    seed: int = DEFAULT_SEED,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    run_mutations: bool = False,
    run_parallel_qcec: bool = False,
    write_outputs: bool = True,
    command_str: str = "",
) -> dict[str, Any]:
    """Run the benchmark matrix, optional mutation suite, and optional parallel QCEC comparison."""
    manifest = load_manifest(circuits_dir, verify_hashes=True)
    selected = manifest["circuits"]
    if circuit_ids is not None:
        wanted = set(circuit_ids)
        selected = [c for c in selected if c["id"] in wanted]
        missing = wanted - {c["id"] for c in selected}
        if missing:
            raise ValueError(f"Unknown circuit ids requested: {sorted(missing)}")

    rows: list[dict[str, Any]] = []
    parallel_rows: list[dict[str, Any]] = []
    engines_seen: set[str] = set()

    for entry in selected:
        qasm_path = circuits_dir / entry["file"]
        unitary_qc, stripped_info = load_and_strip_qasm(qasm_path)
        m_before = circuit_metrics(unitary_qc)

        for target in targets:
            for opt_level in opt_levels:
                baseline = _run_qiskit_baseline(
                    unitary_qc,
                    target=target,
                    opt_level=opt_level,
                    seed=seed,
                )
                certified, _, e2e_pair = _run_certified_lowering(
                    unitary_qc,
                    target=target,
                    opt_level=opt_level,
                    seed=seed,
                    timeout_s=timeout_s,
                )
                engines_seen.add(certified["engine"])

                transform_s = certified["transform_seconds"]
                qcec_s = certified["qcec_seconds"]
                matrix_s = certified["matrix_crosscheck_seconds"]
                cert_core_s = transform_s + qcec_s
                overhead_s = cert_core_s - baseline["seconds"]
                overhead_ratio = cert_core_s / baseline["seconds"] if baseline["seconds"] > 0.0 else None

                q2_after = certified["two_qubit_after"]
                b_q2 = baseline["two_qubit_gates"]
                if q2_after is None:
                    q2_ratio = None
                elif b_q2 > 0:
                    q2_ratio = q2_after / b_q2
                elif q2_after == 0:
                    q2_ratio = 1.0
                else:
                    q2_ratio = None

                d_after = certified["depth_after"]
                b_d = baseline["depth"]
                depth_ratio = (d_after / b_d) if (d_after is not None and b_d > 0) else None

                verdicts_str = ";".join(f"{s['stage']}={s['verdict']}" for s in certified["stages"])

                rows.append(
                    {
                        "circuit_id": entry["id"],
                        "benchmark": entry["benchmark"],
                        "file": entry["file"],
                        "sha256": entry["sha256"],
                        "target": target,
                        "opt_level": opt_level,
                        "seed": seed,
                        "qubits": m_before["qubits"],
                        "depth_before": m_before["depth"],
                        "two_qubit_before": m_before["two_qubit_gates"],
                        "multi_qubit_before": m_before["multi_qubit_gates"],
                        "stripped": stripped_info,
                        "depth_after": d_after,
                        "two_qubit_after": q2_after,
                        "transform_seconds": round(transform_s, 6),
                        "qcec_seconds": round(qcec_s, 6),
                        "matrix_crosscheck_seconds": round(matrix_s, 6),
                        "lowering_seconds": round(transform_s, 6),
                        "verification_seconds": round(qcec_s, 6),
                        "total_certified_seconds": round(cert_core_s, 6),
                        "baseline_seconds": round(baseline["seconds"], 6),
                        "baseline_depth": b_d,
                        "baseline_two_qubit": b_q2,
                        "cert_overhead_seconds": round(overhead_s, 6),
                        "cert_overhead_ratio": round(overhead_ratio, 4) if overhead_ratio is not None else None,
                        "two_qubit_ratio_vs_baseline": round(q2_ratio, 4) if q2_ratio is not None else None,
                        "depth_ratio_vs_baseline": round(depth_ratio, 4) if depth_ratio is not None else None,
                        "ok": certified["ok"],
                        "status": certified["status"],
                        "engine": certified["engine"],
                        "stage_verdicts": verdicts_str,
                        "stages": certified["stages"],
                    }
                )

                if run_parallel_qcec and e2e_pair is not None and certified["e2e_verdict"] is not None:
                    parallel_rows.append(
                        _run_parallel_qcec_check(
                            e2e_pair[0],
                            e2e_pair[1],
                            seq_verdict=certified["e2e_verdict"],
                            seq_ok=certified["e2e_verdict"] in POSITIVE_VERDICTS,
                            meta={
                                "circuit_id": entry["id"],
                                "qubits": m_before["qubits"],
                                "target": target,
                                "opt_level": opt_level,
                            },
                        )
                    )

    mutation_payload: dict[str, Any] | None = None
    if run_mutations:
        mutation_payload = run_mutation_suite(
            circuits_dir,
            selected,
            targets=targets,
            opt_level=2,
            seed=seed,
            timeout_s=timeout_s,
        )

    parallel_payload: dict[str, Any] | None = None
    if run_parallel_qcec:
        verdict_counts: dict[str, int] = defaultdict(int)
        for pr in parallel_rows:
            verdict_counts[pr["par_verdict"]] += 1
        parallel_payload = {
            "summary": {
                "pairs_checked": len(parallel_rows),
                "no_information_count": sum(1 for pr in parallel_rows if pr["par_no_information"]),
                "disagreement_count": sum(1 for pr in parallel_rows if pr["disagrees"]),
                "total_parallel_seconds": round(sum(pr["par_seconds"] for pr in parallel_rows), 4),
                "verdict_counts": dict(sorted(verdict_counts.items())),
            },
            "disagreements": [pr for pr in parallel_rows if pr["disagrees"] or pr["par_no_information"]],
            "results": parallel_rows,
        }

    passed = sum(1 for r in rows if r["ok"])
    failed = len(rows) - passed
    payload: dict[str, Any] = {
        "schema_version": "1.1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "command": command_str,
        "environment": {
            "python_version": platform.python_version(),
            "qiskit_version": qiskit.__version__,
            "mqt_qcec_version": importlib.metadata.version("mqt-qcec"),
            "mqt_core_version": importlib.metadata.version("mqt-core"),
            "mqt_bench_version_manifest": manifest["mqt_bench_version"],
            "engines_used": sorted(engines_seen),
        },
        "config": {
            "targets": list(targets),
            "opt_levels": list(opt_levels),
            "seed": seed,
            "timeout_s": timeout_s,
            "cross_check_max_qubits": DEFAULT_CROSS_CHECK_MAX_QUBITS,
            "basis_gates": list(BASIS_GATES),
        },
        "summary": {
            "total_runs": len(rows),
            "passed": passed,
            "failed": failed,
            "pass_rate": round(passed / len(rows), 4) if rows else 0.0,
            "total_transform_seconds": round(sum(r["transform_seconds"] for r in rows), 4),
            "total_qcec_seconds": round(sum(r["qcec_seconds"] for r in rows), 4),
            "total_matrix_crosscheck_seconds": round(sum(r["matrix_crosscheck_seconds"] for r in rows), 4),
            "total_lowering_seconds": round(sum(r["lowering_seconds"] for r in rows), 4),
            "total_verification_seconds": round(sum(r["verification_seconds"] for r in rows), 4),
            "total_baseline_seconds": round(sum(r["baseline_seconds"] for r in rows), 4),
        },
        "results": rows,
        "mutation": mutation_payload["summary"] if mutation_payload is not None else None,
        "parallel_qcec": parallel_payload["summary"] if parallel_payload is not None else None,
    }

    if write_outputs:
        write_result_files(payload, results_dir, mutation_payload=mutation_payload, parallel_payload=parallel_payload)

    return payload


def _format_markdown_table(payload: dict[str, Any]) -> str:
    """Render the full per-run Markdown table."""
    env = payload["environment"]
    summ = payload["summary"]
    lines = [
        "# MQT Bench Certified Lowering Results",
        "",
        f"- Timestamp (UTC): `{payload['timestamp_utc']}`",
        f"- Engines: `{', '.join(env['engines_used'])}`",
        f"- Versions: `qiskit {env['qiskit_version']}`, `mqt-qcec {env['mqt_qcec_version']}`, "
        f"`mqt-core {env['mqt_core_version']}`, `mqt-bench {env['mqt_bench_version_manifest']}` (manifest)",
        f"- Runs: **{summ['passed']}/{summ['total_runs']} PASS** ({summ['failed']} FAIL)",
        f"- Total time: transform `{summ['total_transform_seconds']:.3f}s`, "
        f"QCEC `{summ['total_qcec_seconds']:.3f}s`, "
        f"matrix cross-check `{summ['total_matrix_crosscheck_seconds']:.3f}s`, "
        f"plain Qiskit baseline `{summ['total_baseline_seconds']:.3f}s`",
        "",
        "| Circuit | Q | Target | Opt | Depth (before -> after / base) | 2Q (before -> after / base) | Transform (s) | QCEC (s) | Matrix (s) | Base (s) | (T+Q)/Base | Status |",
        "| --- | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in payload["results"]:
        d_after = "-" if r["depth_after"] is None else str(r["depth_after"])
        q2_after = "-" if r["two_qubit_after"] is None else str(r["two_qubit_after"])
        ov = "-" if r["cert_overhead_ratio"] is None else f"{r['cert_overhead_ratio']:.2f}x"
        lines.append(
            f"| `{r['circuit_id']}` | {r['qubits']} | {r['target']} | {r['opt_level']} "
            f"| {r['depth_before']} -> {d_after} / {r['baseline_depth']} "
            f"| {r['two_qubit_before']} -> {q2_after} / {r['baseline_two_qubit']} "
            f"| {r['transform_seconds']:.4f} | {r['qcec_seconds']:.4f} "
            f"| {r['matrix_crosscheck_seconds']:.4f} | {r['baseline_seconds']:.4f} "
            f"| {ov} | {r['status']} |"
        )
    lines.append("")
    return "\n".join(lines)


def _format_summary_markdown(
    payload: dict[str, Any],
    mutation_payload: dict[str, Any] | None,
    parallel_payload: dict[str, Any] | None,
) -> str:
    """Render bench/results/SUMMARY.md with all measured aggregates and commands."""
    env = payload["environment"]
    summ = payload["summary"]
    rows = payload["results"]
    pass_rows = [r for r in rows if r["ok"]]
    fail_rows = [r for r in rows if not r["ok"]]

    lines = [
        "# qtm_synth Benchmark Summary (3 to 16 Qubits)",
        "",
        f"- Command: `{payload.get('command') or 'python bench/mqt_bench/run.py'}`",
        f"- Timestamp (UTC): `{payload['timestamp_utc']}`",
        f"- Stack: Python `{env['python_version']}`, Qiskit `{env['qiskit_version']}`, "
        f"MQT QCEC `{env['mqt_qcec_version']}`, MQT Core `{env['mqt_core_version']}`, "
        f"MQT Bench `{env['mqt_bench_version_manifest']}` (manifest)",
        f"- Config: targets `{', '.join(payload['config']['targets'])}`, "
        f"opt levels `{payload['config']['opt_levels']}`, seed `{payload['config']['seed']}`, "
        f"QCEC per-check timeout `{payload['config']['timeout_s']}s`, "
        f"matrix cross-check limit `{payload['config']['cross_check_max_qubits']}q`",
        "",
        "## Overall Pass/Fail",
        "",
        f"- Total matrix runs: **{summ['total_runs']}** ({summ['passed']} PASS, {summ['failed']} FAIL, "
        f"pass rate `{summ['pass_rate'] * 100:.2f}%`).",
        f"- Total transform time: `{summ['total_transform_seconds']:.3f}s`; "
        f"total QCEC time: `{summ['total_qcec_seconds']:.3f}s`; "
        f"total matrix cross-check time (<=8q): `{summ['total_matrix_crosscheck_seconds']:.3f}s`; "
        f"total plain Qiskit baseline time: `{summ['total_baseline_seconds']:.3f}s`.",
        "",
    ]

    if fail_rows:
        fail_by_circuit: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in fail_rows:
            fail_by_circuit[r["circuit_id"]].append(r)
        lines.append("### Failures (listed, never dropped)")
        lines.append("")
        lines.append("| Circuit | Qubits | Fails / 12 | Sample Stage Verdicts |")
        lines.append("| --- | ---: | ---: | --- |")
        for cid, frows in sorted(fail_by_circuit.items()):
            sample = frows[0]["stage_verdicts"]
            lines.append(f"| `{cid}` | {frows[0]['qubits']} | {len(frows)} | `{sample}` |")
        lines.append("")

    # 1. Certification overhead by qubit width (PASS runs for clean timing, plus fail count)
    lines.extend(
        [
            "## Certification Overhead by Qubit Width",
            "",
            "Overhead ratio is `(transform_seconds + qcec_seconds) / baseline_seconds`.",
            "Matrix cross-check (`check_by_matrix`, enabled up to 8 qubits) is reported separately.",
            "",
            "| Qubits | Runs (PASS/Total) | Median Transform (s) | Median QCEC (s) | Median Matrix (s) | Max Matrix (s) | Median (T+Q)/Base | Worst (T+Q)/Base | Worst Circuit |",
            "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    widths = sorted({r["qubits"] for r in rows})
    for w in widths:
        w_all = [r for r in rows if r["qubits"] == w]
        w_pass = [r for r in w_all if r["ok"]]
        w_use = w_pass if w_pass else w_all
        ratios = [r["cert_overhead_ratio"] for r in w_use if r["cert_overhead_ratio"] is not None]
        worst_row = max(w_use, key=lambda r: r["cert_overhead_ratio"] or -1.0)
        med_t = _median([r["transform_seconds"] for r in w_use]) or 0.0
        med_q = _median([r["qcec_seconds"] for r in w_use]) or 0.0
        med_m = _median([r["matrix_crosscheck_seconds"] for r in w_use]) or 0.0
        max_m = _max_or_none([r["matrix_crosscheck_seconds"] for r in w_use]) or 0.0
        med_ov = _median(ratios)
        max_ov = _max_or_none(ratios)
        lines.append(
            f"| {w} | {len(w_pass)}/{len(w_all)} | {med_t:.4f} | {med_q:.4f} "
            f"| {med_m:.4f} | {max_m:.4f} "
            f"| {med_ov:.2f}x | {max_ov:.2f}x | `{worst_row['circuit_id']}` ({worst_row['target']}, L{worst_row['opt_level']}) |"
        )
    lines.append("")

    # 2. Quality vs one-shot baseline
    lines.extend(
        [
            "## Quality vs Plain Qiskit One-Shot Baseline (PASS Runs)",
            "",
            "Ratios are `staged / baseline` (values `< 1.00` mean staged lowering is better; `> 1.00` mean staged lowering is worse).",
            "",
            "| Target | Opt | PASS Runs | Median 2Q Ratio | Worst 2Q Ratio | Worse 2Q Count | Median Depth Ratio | Worst Depth Ratio | Worse Depth Count |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for target in payload["config"]["targets"]:
        for opt in payload["config"]["opt_levels"]:
            sub = [r for r in pass_rows if r["target"] == target and r["opt_level"] == opt]
            q2_ratios = [r["two_qubit_ratio_vs_baseline"] for r in sub if r["two_qubit_ratio_vs_baseline"] is not None]
            d_ratios = [r["depth_ratio_vs_baseline"] for r in sub if r["depth_ratio_vs_baseline"] is not None]
            worse_q2 = sum(1 for v in q2_ratios if v > 1.0)
            worse_d = sum(1 for v in d_ratios if v > 1.0)
            lines.append(
                f"| {target} | {opt} | {len(sub)} "
                f"| {(_median(q2_ratios) or 0.0):.3f} | {(_max_or_none(q2_ratios) or 0.0):.3f} | {worse_q2} "
                f"| {(_median(d_ratios) or 0.0):.3f} | {(_max_or_none(d_ratios) or 0.0):.3f} | {worse_d} |"
            )
    lines.append("")

    # Top 5 worst 2Q cases where staged > baseline
    worse_q2_rows = sorted(
        [r for r in pass_rows if (r["two_qubit_ratio_vs_baseline"] or 0.0) > 1.0],
        key=lambda r: r["two_qubit_ratio_vs_baseline"] or 0.0,
        reverse=True,
    )
    if worse_q2_rows:
        lines.append("### Worst Two-Qubit Regressions vs Baseline")
        lines.append("")
        lines.append("| Circuit | Target | Opt | Staged 2Q | Baseline 2Q | Ratio | Staged Depth | Baseline Depth |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for r in worse_q2_rows[:8]:
            lines.append(
                f"| `{r['circuit_id']}` | {r['target']} | {r['opt_level']} "
                f"| {r['two_qubit_after']} | {r['baseline_two_qubit']} "
                f"| {r['two_qubit_ratio_vs_baseline']:.3f}x "
                f"| {r['depth_after']} | {r['baseline_depth']} |"
            )
        lines.append("")

    # 3. Mutation testing
    if mutation_payload is not None:
        ms = mutation_payload["summary"]
        lines.extend(
            [
                "## Mutation Testing (Single-Gate Faults After Mapping, Opt Level 2)",
                "",
                f"- Total `(circuit, target)` cases: `{ms['total_cases']}`",
                f"- Reached `mapping` stage and mutated: `{ms['reached_mapping']}` "
                f"(failed before mapping: `{ms['skipped_before_mapping']}`)",
                f"- Rejected after mutation: **{ms['rejected_after_mapping']} / {ms['reached_mapping']}**",
                f"- Escapes: **{ms['escapes']}**",
                "",
                "| Fault Type | Tested | Rejected | Escaped |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for ft, counts in ms["by_fault"].items():
            lines.append(f"| `{ft}` | {counts['tested']} | {counts['rejected']} | {counts['escaped']} |")
        lines.append("")
        if mutation_payload["escapes"]:
            lines.append("### Escaped Mutations")
            lines.append("")
            for esc in mutation_payload["escapes"]:
                lines.append(
                    f"- `{esc['circuit_id']}` ({esc['target']}): fault `{esc['fault_applied']}`, "
                    f"mapping verdict `{esc['mapping_verdict']}`"
                )
            lines.append("")

    # 4. Sequential vs Default Parallel QCEC
    if parallel_payload is not None:
        ps = parallel_payload["summary"]
        lines.extend(
            [
                "## Sequential vs Default Parallel QCEC (End-to-End Pairs)",
                "",
                f"- End-to-end circuit pairs checked with default `qcec.verify(a, b)` (no options): `{ps['pairs_checked']}`",
                f"- `no_information` count: **{ps['no_information_count']}**",
                f"- Disagreements with sequential QCEC: **{ps['disagreement_count']}**",
                f"- Total default parallel QCEC time: `{ps['total_parallel_seconds']:.3f}s`",
                f"- Default parallel verdict distribution: `{ps['verdict_counts']}`",
                "",
            ]
        )
        if parallel_payload["disagreements"]:
            lines.append("### Parallel QCEC `no_information` / Disagreement Cases")
            lines.append("")
            lines.append("| Circuit | Qubits | Target | Opt | Sequential Verdict | Default Parallel Verdict | Parallel (s) |")
            lines.append("| --- | ---: | --- | ---: | --- | --- | ---: |")
            for d in parallel_payload["disagreements"][:20]:
                lines.append(
                    f"| `{d['circuit_id']}` | {d['qubits']} | {d['target']} | {d['opt_level']} "
                    f"| `{d['seq_verdict']}` | `{d['par_verdict']}` | {d['par_seconds']:.4f} |"
                )
            lines.append("")

    return "\n".join(lines)


def write_result_files(
    payload: dict[str, Any],
    results_dir: Path,
    *,
    mutation_payload: dict[str, Any] | None = None,
    parallel_payload: dict[str, Any] | None = None,
) -> None:
    """Write JSON, CSV, Markdown table, and SUMMARY.md into ``results_dir``."""
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "mqt_bench_results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    csv_fields = [
        "circuit_id",
        "benchmark",
        "target",
        "opt_level",
        "seed",
        "qubits",
        "depth_before",
        "two_qubit_before",
        "multi_qubit_before",
        "depth_after",
        "two_qubit_after",
        "transform_seconds",
        "qcec_seconds",
        "matrix_crosscheck_seconds",
        "total_certified_seconds",
        "baseline_seconds",
        "baseline_depth",
        "baseline_two_qubit",
        "cert_overhead_seconds",
        "cert_overhead_ratio",
        "two_qubit_ratio_vs_baseline",
        "depth_ratio_vs_baseline",
        "status",
        "engine",
        "stage_verdicts",
    ]
    with (results_dir / "mqt_bench_results.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        for row in payload["results"]:
            writer.writerow({k: row[k] for k in csv_fields})

    (results_dir / "mqt_bench_results.md").write_text(_format_markdown_table(payload), encoding="utf-8")

    if mutation_payload is not None:
        (results_dir / "mutation_results.json").write_text(
            json.dumps(mutation_payload, indent=2) + "\n", encoding="utf-8"
        )
    if parallel_payload is not None:
        (results_dir / "parallel_qcec_results.json").write_text(
            json.dumps(parallel_payload, indent=2) + "\n", encoding="utf-8"
        )

    (results_dir / "SUMMARY.md").write_text(
        _format_summary_markdown(payload, mutation_payload, parallel_payload),
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run MQT Bench circuits through certified lowering.")
    parser.add_argument("--circuits-dir", type=Path, default=DEFAULT_CIRCUITS_DIR)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--targets", nargs="+", default=list(DEFAULT_TARGETS))
    parser.add_argument("--opt-levels", nargs="+", type=int, default=list(DEFAULT_OPT_LEVELS))
    parser.add_argument("--circuits", nargs="+", default=None, help="Optional subset of circuit IDs.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    parser.add_argument("--no-mutations", action="store_true", help="Skip post-mapping mutation testing.")
    parser.add_argument("--no-parallel-qcec", action="store_true", help="Skip default parallel QCEC comparison.")
    args = parser.parse_args(argv)

    import sys

    cmd_str = " ".join([sys.executable, *sys.argv])
    payload = run_benchmarks(
        circuits_dir=args.circuits_dir,
        results_dir=args.results_dir,
        targets=tuple(args.targets),
        opt_levels=tuple(args.opt_levels),
        circuit_ids=args.circuits,
        seed=args.seed,
        timeout_s=args.timeout,
        run_mutations=not args.no_mutations,
        run_parallel_qcec=not args.no_parallel_qcec,
        write_outputs=True,
        command_str=cmd_str,
    )
    summ = payload["summary"]
    print(
        f"Completed {summ['total_runs']} runs: {summ['passed']} PASS, {summ['failed']} FAIL "
        f"(transform={summ['total_transform_seconds']:.3f}s, "
        f"qcec={summ['total_qcec_seconds']:.3f}s, "
        f"matrix={summ['total_matrix_crosscheck_seconds']:.3f}s, "
        f"baseline={summ['total_baseline_seconds']:.3f}s)."
    )
    if payload["mutation"] is not None:
        ms = payload["mutation"]
        print(
            f"Mutations: {ms['rejected_after_mapping']}/{ms['reached_mapping']} rejected "
            f"(escapes={ms['escapes']}, skipped_before_mapping={ms['skipped_before_mapping']})."
        )
    if payload["parallel_qcec"] is not None:
        ps = payload["parallel_qcec"]
        print(
            f"Default parallel QCEC: {ps['pairs_checked']} pairs, "
            f"no_information={ps['no_information_count']}, "
            f"disagreements={ps['disagreement_count']}."
        )
    return 0 if summ["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
