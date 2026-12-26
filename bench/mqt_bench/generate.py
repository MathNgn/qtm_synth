# Copyright 2026 Alan J. Coppola
# SPDX-License-Identifier: Apache-2.0
"""Generate target-independent MQT Bench OpenQASM circuits and manifest.json.

Run this script under ``.venv-bench/bin/python`` because
``mqt.bench`` 2.4.0 requires ``mqt-core>=4.2`` while ``mqt.qcec`` 3.12.1 in the
shared environment pins ``mqt-core~=3.12.0``.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import platform
from pathlib import Path
from typing import Any

import numpy as np
import qiskit
import qiskit.qasm2
from mqt.bench import BenchmarkLevel, get_benchmark

DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "circuits"
DEFAULT_PARAM_SEED = 42

# Representative algorithm-level MQT Bench suite spanning 3 to 16 qubits.
DEFAULT_SPECS: tuple[dict[str, Any], ...] = (
    # Small suite (3 to 8 qubits)
    {"id": "ghz_3q", "benchmark": "ghz", "circuit_size": 3, "kwargs": {}},
    {"id": "ghz_8q", "benchmark": "ghz", "circuit_size": 8, "kwargs": {}},
    {"id": "dj_5q", "benchmark": "dj", "circuit_size": 5, "kwargs": {}},
    {"id": "qft_4q", "benchmark": "qft", "circuit_size": 4, "kwargs": {}},
    {"id": "qft_6q", "benchmark": "qft", "circuit_size": 6, "kwargs": {}},
    {"id": "qpeexact_4q", "benchmark": "qpeexact", "circuit_size": 4, "kwargs": {}},
    {"id": "qpeinexact_5q", "benchmark": "qpeinexact", "circuit_size": 5, "kwargs": {}},
    {"id": "grover_4q", "benchmark": "grover", "circuit_size": 4, "kwargs": {}},
    {"id": "qaoa_4q", "benchmark": "qaoa", "circuit_size": 4, "kwargs": {}},
    {"id": "wstate_5q", "benchmark": "wstate", "circuit_size": 5, "kwargs": {}},
    {"id": "graphstate_6q", "benchmark": "graphstate", "circuit_size": 6, "kwargs": {}},
    {"id": "vqe_su2_4q", "benchmark": "vqe_su2", "circuit_size": 4, "kwargs": {}},
    # Wider scaling suite (10, 12, 14, 16 qubits)
    {"id": "ghz_10q", "benchmark": "ghz", "circuit_size": 10, "kwargs": {}},
    {"id": "ghz_12q", "benchmark": "ghz", "circuit_size": 12, "kwargs": {}},
    {"id": "ghz_14q", "benchmark": "ghz", "circuit_size": 14, "kwargs": {}},
    {"id": "ghz_16q", "benchmark": "ghz", "circuit_size": 16, "kwargs": {}},
    {"id": "dj_10q", "benchmark": "dj", "circuit_size": 10, "kwargs": {}},
    {"id": "dj_12q", "benchmark": "dj", "circuit_size": 12, "kwargs": {}},
    {"id": "dj_14q", "benchmark": "dj", "circuit_size": 14, "kwargs": {}},
    {"id": "dj_16q", "benchmark": "dj", "circuit_size": 16, "kwargs": {}},
    {"id": "graphstate_10q", "benchmark": "graphstate", "circuit_size": 10, "kwargs": {}},
    {"id": "graphstate_12q", "benchmark": "graphstate", "circuit_size": 12, "kwargs": {}},
    {"id": "graphstate_14q", "benchmark": "graphstate", "circuit_size": 14, "kwargs": {}},
    {"id": "graphstate_16q", "benchmark": "graphstate", "circuit_size": 16, "kwargs": {}},
    {"id": "wstate_10q", "benchmark": "wstate", "circuit_size": 10, "kwargs": {}},
    {"id": "wstate_12q", "benchmark": "wstate", "circuit_size": 12, "kwargs": {}},
    {"id": "wstate_14q", "benchmark": "wstate", "circuit_size": 14, "kwargs": {}},
    {"id": "wstate_16q", "benchmark": "wstate", "circuit_size": 16, "kwargs": {}},
    {"id": "cdkm_adder_10q", "benchmark": "cdkm_ripple_carry_adder", "circuit_size": 10, "kwargs": {}},
    {"id": "cdkm_adder_12q", "benchmark": "cdkm_ripple_carry_adder", "circuit_size": 12, "kwargs": {}},
    {"id": "cdkm_adder_14q", "benchmark": "cdkm_ripple_carry_adder", "circuit_size": 14, "kwargs": {}},
    {"id": "cdkm_adder_16q", "benchmark": "cdkm_ripple_carry_adder", "circuit_size": 16, "kwargs": {}},
    {"id": "qft_10q", "benchmark": "qft", "circuit_size": 10, "kwargs": {}},
    {"id": "qft_12q", "benchmark": "qft", "circuit_size": 12, "kwargs": {}},
    {"id": "qpeexact_10q", "benchmark": "qpeexact", "circuit_size": 10, "kwargs": {}},
    {"id": "qpeexact_12q", "benchmark": "qpeexact", "circuit_size": 12, "kwargs": {}},
    {"id": "qaoa_10q", "benchmark": "qaoa", "circuit_size": 10, "kwargs": {}},
    {"id": "qaoa_12q", "benchmark": "qaoa", "circuit_size": 12, "kwargs": {}},
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _bind_deterministic(qc: qiskit.QuantumCircuit, seed: int) -> qiskit.QuantumCircuit:
    """Bind any free parameters deterministically in [0, 2*pi)."""
    if qc.num_parameters == 0:
        return qc
    rng = np.random.default_rng(seed)
    ordered = sorted(qc.parameters, key=lambda p: p.name)
    values = rng.uniform(0.0, 2.0 * math.pi, size=len(ordered))
    return qc.assign_parameters(dict(zip(ordered, values.tolist(), strict=True)), inplace=False)


def _build_circuit(spec: dict[str, Any], param_seed: int) -> tuple[qiskit.QuantumCircuit, dict[str, Any]]:
    """Build one algorithm-level benchmark circuit with deterministic seeding."""
    name = spec["benchmark"]
    size = int(spec["circuit_size"])
    kwargs = dict(spec.get("kwargs", {}))

    # For graphstate, pass an explicit seed via the benchmark module if supported,
    # otherwise fall back to get_benchmark with numpy legacy seed fixed.
    np.random.seed(param_seed)
    if name == "graphstate":
        from mqt.bench.benchmarks import graphstate as gs_mod

        qc = gs_mod.create_circuit(size, degree=2, seed=param_seed)
        recorded_params: dict[str, Any] = {"degree": 2, "seed": param_seed}
    elif name == "qaoa":
        from mqt.bench.benchmarks import qaoa as qaoa_mod

        qc = qaoa_mod.create_circuit(size, repetitions=2, seed=param_seed)
        qc = _bind_deterministic(qc, param_seed)
        recorded_params = {"repetitions": 2, "seed": param_seed, "param_seed": param_seed}
    else:
        qc = get_benchmark(
            benchmark=name,
            level=BenchmarkLevel.ALG,
            circuit_size=size,
            random_parameters=False,
            **kwargs,
        )
        recorded_params = dict(kwargs)
        if qc.num_parameters > 0:
            qc = _bind_deterministic(qc, param_seed)
            recorded_params["param_seed"] = param_seed

    return qc, recorded_params


def generate_suite(
    out_dir: Path = DEFAULT_OUT_DIR,
    specs: tuple[dict[str, Any], ...] = DEFAULT_SPECS,
    param_seed: int = DEFAULT_PARAM_SEED,
) -> dict[str, Any]:
    """Generate OpenQASM 2 files and manifest.json in ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []

    for idx, spec in enumerate(specs):
        cid = spec["id"]
        qc, recorded_params = _build_circuit(spec, param_seed + idx)
        qasm_text = qiskit.qasm2.dumps(qc)
        if not qasm_text.endswith("\n"):
            qasm_text += "\n"
        qasm_bytes = qasm_text.encode("utf-8")
        filename = f"{cid}.qasm"
        (out_dir / filename).write_bytes(qasm_bytes)

        ops = {str(k): int(v) for k, v in sorted(qc.count_ops().items())}
        entries.append(
            {
                "id": cid,
                "benchmark": spec["benchmark"],
                "circuit_size": int(spec["circuit_size"]),
                "level": BenchmarkLevel.ALG.name.lower(),
                "params": recorded_params,
                "file": filename,
                "sha256": _sha256_bytes(qasm_bytes),
                "num_qubits": int(qc.num_qubits),
                "num_clbits": int(qc.num_clbits),
                "depth": int(qc.depth()),
                "ops": ops,
            }
        )

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "mqt_bench_version": importlib.metadata.version("mqt-bench"),
        "mqt_core_version": importlib.metadata.version("mqt-core"),
        "qiskit_version": qiskit.__version__,
        "python_version": platform.python_version(),
        "level": BenchmarkLevel.ALG.name.lower(),
        "qasm_format": "openqasm2",
        "parameter_seed": param_seed,
        "circuits": entries,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate MQT Bench OpenQASM 2 circuits and manifest.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for QASM files.")
    parser.add_argument("--seed", type=int, default=DEFAULT_PARAM_SEED, help="Base deterministic seed.")
    args = parser.parse_args(argv)

    manifest = generate_suite(out_dir=args.out_dir, param_seed=args.seed)
    print(
        f"Generated {len(manifest['circuits'])} circuits in {args.out_dir} "
        f"(mqt-bench {manifest['mqt_bench_version']}, mqt-core {manifest['mqt_core_version']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
