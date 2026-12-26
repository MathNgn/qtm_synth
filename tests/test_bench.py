# Copyright 2026 Alan J. Coppola
# SPDX-License-Identifier: Apache-2.0
"""Tests for MQT Bench manifest integrity, runner, failure detection, and Metriq export."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CIRCUITS_DIR = REPO_ROOT / "bench" / "mqt_bench" / "circuits"


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bench_run = _load_module("bench_mqt_run", REPO_ROOT / "bench" / "mqt_bench" / "run.py")
metriq_export = _load_module("bench_metriq_export", REPO_ROOT / "bench" / "metriq" / "export.py")


def test_manifest_hashes_match_files() -> None:
    manifest = bench_run.load_manifest(CIRCUITS_DIR, verify_hashes=True)
    assert len(manifest["circuits"]) >= 10
    for entry in manifest["circuits"]:
        qasm_path = CIRCUITS_DIR / entry["file"]
        assert qasm_path.exists(), f"Missing QASM file: {qasm_path}"
        digest = hashlib.sha256(qasm_path.read_bytes()).hexdigest()
        assert digest == entry["sha256"]


def test_manifest_detects_tampered_file(tmp_path: Path) -> None:
    manifest = json.loads((CIRCUITS_DIR / "manifest.json").read_text(encoding="utf-8"))
    first = manifest["circuits"][0]
    (tmp_path / first["file"]).write_text("OPENQASM 2.0;\n// tampered\n", encoding="utf-8")
    (tmp_path / "manifest.json").write_text(
        json.dumps({**manifest, "circuits": [first]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        bench_run.load_manifest(tmp_path, verify_hashes=True)


def test_run_two_tiny_circuits_pass(tmp_path: Path) -> None:
    payload = bench_run.run_benchmarks(
        circuits_dir=CIRCUITS_DIR,
        results_dir=tmp_path,
        targets=("line",),
        opt_levels=(1,),
        circuit_ids=["ghz_3q", "qft_4q"],
        seed=7,
        timeout_s=30.0,
        run_mutations=True,
        run_parallel_qcec=True,
        write_outputs=True,
    )
    assert payload["summary"]["total_runs"] == 2
    assert payload["summary"]["passed"] == 2
    assert payload["summary"]["failed"] == 0
    for row in payload["results"]:
        assert row["ok"] is True
        assert row["status"] == "PASS"
        assert row["stripped"]["stripped_measurements"] > 0
        assert row["baseline_seconds"] >= 0.0
        assert row["transform_seconds"] >= 0.0
        assert row["qcec_seconds"] >= 0.0
        assert row["matrix_crosscheck_seconds"] >= 0.0
        assert row["two_qubit_ratio_vs_baseline"] is not None
        assert row["depth_ratio_vs_baseline"] is not None

    assert payload["mutation"]["reached_mapping"] == 2
    assert payload["mutation"]["rejected_after_mapping"] == 2
    assert payload["mutation"]["escapes"] == 0
    assert payload["parallel_qcec"]["pairs_checked"] == 2
    assert payload["parallel_qcec"]["disagreement_count"] == 0

    assert (tmp_path / "mqt_bench_results.json").exists()
    assert (tmp_path / "mqt_bench_results.csv").exists()
    assert (tmp_path / "mqt_bench_results.md").exists()
    assert (tmp_path / "SUMMARY.md").exists()
    assert (tmp_path / "mutation_results.json").exists()
    assert (tmp_path / "parallel_qcec_results.json").exists()


def test_corrupted_lowered_circuit_reports_fail() -> None:
    unitary_qc, _ = bench_run.load_and_strip_qasm(CIRCUITS_DIR / "ghz_3q.qasm")

    # 1. Direct equivalence check on a corrupted lowered circuit must report FAIL.
    cert_info, lowered_qc, _ = bench_run._run_certified_lowering(
        unitary_qc,
        target="line",
        opt_level=1,
        seed=7,
        timeout_s=30.0,
    )
    assert cert_info["ok"] is True
    assert lowered_qc is not None

    corrupted = lowered_qc.copy()
    corrupted.x(0)
    chk = bench_run.verify_equivalence(unitary_qc, corrupted, timeout_s=30.0)
    assert chk["ok"] is False
    assert chk["verdict"] == "not_equivalent"

    # 2. Tampering inside qtm_synth.lower.lower_circuit must also fail certification.
    from qtm_synth.lower import lower_circuit

    def _corrupt_mapping(stage_name: str, qc: Any) -> Any:
        if stage_name == "mapping":
            bad = qc.copy()
            bad.x(0)
            return bad
        return qc

    tampered = lower_circuit(unitary_qc, target="line", opt_level=1, seed=7, _tamper=_corrupt_mapping)
    assert tampered.ok is False
    assert any(not st["ok"] for st in tampered.stages)


def test_metriq_export_validates_pass_and_fail_records(tmp_path: Path) -> None:
    payload = bench_run.run_benchmarks(
        circuits_dir=CIRCUITS_DIR,
        results_dir=tmp_path,
        targets=("line",),
        opt_levels=(0,),
        circuit_ids=["ghz_3q"],
        seed=7,
        timeout_s=30.0,
        write_outputs=False,
    )
    # Append a synthetic FAIL row to verify non-completed outcome handling.
    fail_row = dict(payload["results"][0])
    fail_row["circuit_id"] = "ghz_3q_corrupted"
    fail_row["ok"] = False
    fail_row["status"] = "FAIL"
    fail_row["stage_verdicts"] = "mapping=not_equivalent"
    payload["results"].append(fail_row)

    in_path = tmp_path / "bench.json"
    out_path = tmp_path / "metriq.json"
    in_path.write_text(json.dumps(payload), encoding="utf-8")

    records = metriq_export.export_file(in_path, out_path, print_payload=False)
    assert len(records) == 2
    assert records[0]["outcome"] == "completed"
    assert records[0]["results"] is not None
    assert records[0]["results"]["certified_pass"] == 1.0
    assert records[1]["outcome"] == "error"
    assert records[1]["results"] is None
    assert "outcome_detail" in records[1]
    assert out_path.exists()
