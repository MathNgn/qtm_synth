# Copyright 2026 Alan J. Coppola
# SPDX-License-Identifier: Apache-2.0
"""Export qtm_synth MQT Bench results into a Metriq (metriq-data) JSON payload.

This script performs purely local conversion and JSON Schema validation.
It does NOT upload anything and does NOT require credentials or network access.
Uploading to ``unitaryfoundation/metriq-data`` is always a manual decision.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

DEFAULT_INPUT = Path(__file__).resolve().parent.parent / "results" / "mqt_bench_results.json"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "results" / "metriq_export.json"
PROPOSED_JOB_TYPE = "qtm_synth_certified_lowering"

# Draft 2020-12 JSON Schema derived from the documented metriq-data record format:
# - https://unitaryfoundation.github.io/metriq-gym/getting-started/metriq-platform/
# - https://raw.githubusercontent.com/unitaryfoundation/metriq-data/main/README.md
METRIQ_DATA_ARRAY_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Metriq Data Benchmark Records (qtm_synth export)",
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": [
            "app_version",
            "timestamp",
            "suite_id",
            "job_type",
            "outcome",
            "results",
            "platform",
            "params",
        ],
        "additionalProperties": False,
        "properties": {
            "app_version": {"type": "string", "minLength": 1},
            "timestamp": {
                "type": "string",
                "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00$",
            },
            "suite_id": {"type": ["string", "null"]},
            "job_type": {"type": "string", "minLength": 1},
            "outcome": {
                "type": "string",
                "enum": ["completed", "error", "unsupported", "not_applicable"],
            },
            "outcome_detail": {
                "type": "object",
                "required": ["reason", "error_message", "source"],
                "additionalProperties": False,
                "properties": {
                    "reason": {"type": "string"},
                    "error_message": {"type": "string"},
                    "source": {"type": "string"},
                },
            },
            "results": {
                "type": ["object", "null"],
                "additionalProperties": {
                    "oneOf": [
                        {"type": "number"},
                        {
                            "type": "object",
                            "required": ["value", "uncertainty"],
                            "additionalProperties": False,
                            "properties": {
                                "value": {"type": "number"},
                                "uncertainty": {"type": ["number", "null"]},
                            },
                        },
                    ]
                },
            },
            "platform": {
                "type": "object",
                "required": ["provider", "device"],
                "additionalProperties": False,
                "properties": {
                    "provider": {"type": "string", "minLength": 1},
                    "device": {"type": "string", "minLength": 1},
                    "device_metadata": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "num_qubits": {"type": "integer", "minimum": 1},
                            "simulator": {"type": "boolean"},
                            "version": {"type": "string"},
                            "hardware_manufacturer": {"type": "string"},
                        },
                    },
                },
            },
            "params": {
                "type": "object",
                "required": ["benchmark_name"],
                "properties": {
                    "benchmark_name": {"type": "string", "minLength": 1},
                },
                "additionalProperties": True,
            },
        },
    },
}


def _normalize_utc_timestamp(ts: str | None) -> str:
    """Return an ISO 8601 UTC timestamp with explicit ``+00:00`` offset."""
    if ts:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    else:
        dt = datetime.now(timezone.utc)
    return dt.isoformat()


def _qtm_synth_version() -> str:
    try:
        return importlib.metadata.version("qtm-synth")
    except importlib.metadata.PackageNotFoundError:
        try:
            return importlib.metadata.version("qtm_synth")
        except importlib.metadata.PackageNotFoundError:
            return "0.1.0"


def validate_metriq_payload(records: list[dict[str, Any]]) -> None:
    """Validate ``records`` against the Draft 2020-12 schema and outcome rules."""
    validator = Draft202012Validator(METRIQ_DATA_ARRAY_SCHEMA)
    errors = sorted(validator.iter_errors(records), key=lambda e: list(e.path))
    if errors:
        msg = "; ".join(f"{list(e.path)}: {e.message}" for e in errors[:5])
        raise ValueError(f"Metriq payload failed JSON Schema validation: {msg}")

    for idx, rec in enumerate(records):
        if rec["outcome"] == "completed":
            if rec["results"] is None:
                raise ValueError(f"Record {idx} has outcome='completed' but results=None")
            if "outcome_detail" in rec:
                raise ValueError(f"Record {idx} has outcome='completed' and unexpected outcome_detail")
        else:
            if rec["results"] is not None:
                raise ValueError(f"Record {idx} has outcome={rec['outcome']!r} but non-null results")
            if "outcome_detail" not in rec:
                raise ValueError(f"Record {idx} has outcome={rec['outcome']!r} without outcome_detail")


def build_metriq_payload(bench_payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert ``mqt_bench_results.json`` into a list of ``metriq-data`` records."""
    env = bench_payload.get("environment", {})
    cfg = bench_payload.get("config", {})
    timestamp = _normalize_utc_timestamp(bench_payload.get("timestamp_utc"))
    suite_stamp = timestamp.replace(":", "").replace("-", "").split(".")[0]
    suite_id = f"qtm_synth-mqt_bench-{suite_stamp}Z"
    app_version = f"qtm_synth-{_qtm_synth_version()}"
    stack_version = (
        f"qiskit-{env.get('qiskit_version', 'unknown')}"
        f"+mqt-qcec-{env.get('mqt_qcec_version', 'unknown')}"
    )

    records: list[dict[str, Any]] = []
    for row in bench_payload.get("results", []):
        ok = bool(row.get("ok", False))
        record: dict[str, Any] = {
            "app_version": app_version,
            "timestamp": timestamp,
            "suite_id": suite_id,
            "job_type": PROPOSED_JOB_TYPE,
            "outcome": "completed" if ok else "error",
            "platform": {
                "provider": "qtm_synth_compiler",
                "device": f"superconducting_{row['target']}",
                "device_metadata": {
                    "num_qubits": int(row["qubits"]),
                    "simulator": True,
                    "version": stack_version,
                },
            },
            "params": {
                "benchmark_name": PROPOSED_JOB_TYPE,
                "circuit_id": str(row["circuit_id"]),
                "mqt_benchmark": str(row["benchmark"]),
                "circuit_sha256": str(row["sha256"]),
                "num_qubits": int(row["qubits"]),
                "target": str(row["target"]),
                "opt_level": int(row["opt_level"]),
                "seed": int(row["seed"]),
                "basis_gates": list(cfg.get("basis_gates", ["rz", "sx", "x", "cx"])),
                "engine": str(row.get("engine", "unknown")),
            },
            "results": None,
        }

        if ok:
            metrics: dict[str, Any] = {
                "certified_pass": 1.0,
                "depth_before": int(row["depth_before"]),
                "depth_after": int(row["depth_after"]),
                "two_qubit_before": int(row["two_qubit_before"]),
                "two_qubit_after": int(row["two_qubit_after"]),
                "lowering_seconds": float(row["lowering_seconds"]),
                "verification_seconds": float(row["verification_seconds"]),
                "total_certified_seconds": float(row["total_certified_seconds"]),
                "baseline_seconds": float(row["baseline_seconds"]),
                "cert_overhead_seconds": float(row["cert_overhead_seconds"]),
                "score": {
                    "value": float(row["two_qubit_after"]),
                    "uncertainty": None,
                },
            }
            if row.get("cert_overhead_ratio") is not None:
                metrics["cert_overhead_ratio"] = float(row["cert_overhead_ratio"])
            record["results"] = metrics
        else:
            record["outcome_detail"] = {
                "reason": "Equivalence certification failed or was inconclusive",
                "error_message": str(row.get("stage_verdicts", "unknown failure")),
                "source": "qtm_synth.lower",
            }

        records.append(record)

    validate_metriq_payload(records)
    return records


def export_file(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    *,
    print_payload: bool = True,
) -> list[dict[str, Any]]:
    """Load ``input_path``, build & validate Metriq records, write ``output_path``."""
    bench_payload = json.loads(input_path.read_text(encoding="utf-8"))
    records = build_metriq_payload(bench_payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(records, indent=2) + "\n"
    output_path.write_text(text, encoding="utf-8")
    if print_payload:
        print(text, end="")
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert mqt_bench_results.json to a validated Metriq (metriq-data) JSON array."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to mqt_bench_results.json.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path to write metriq_export.json.")
    parser.add_argument("--quiet", action="store_true", help="Do not print the full JSON payload to stdout.")
    args = parser.parse_args(argv)

    records = export_file(args.input, args.output, print_payload=not args.quiet)
    if args.quiet:
        print(f"Validated and wrote {len(records)} Metriq records to {args.output} (no upload performed).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
