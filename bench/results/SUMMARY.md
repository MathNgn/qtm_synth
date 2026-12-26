# qtm_synth Benchmark Summary (3 to 16 Qubits)

- Command: `python bench/mqt_bench/run.py --timeout 10.0`
- Timestamp (UTC): `2026-12-26T07:20:05.179338+00:00`
- Stack: Python `3.14.8`, Qiskit `2.6.3`, MQT QCEC `3.12.1`, MQT Core `3.12.0`, MQT Bench `2.4.0` (manifest)
- Config: targets `line, grid, heavy_hex`, opt levels `[0, 1, 2, 3]`, seed `7`, QCEC per-check timeout `10.0s`, matrix cross-check limit `8q`

## Overall Pass/Fail

- Total matrix runs: **456** (450 PASS, 6 FAIL, pass rate `98.68%`).
- Total transform time: `14.056s`; total QCEC time: `340.727s`; total matrix cross-check time (<=8q): `2.079s`; total plain Qiskit baseline time: `5.095s`.

### Failures (listed, never dropped)

| Circuit | Qubits | Fails / 12 | Sample Stage Verdicts |
| --- | ---: | ---: | --- |
| `qaoa_12q` | 12 | 6 | `synthesis=equivalent_up_to_global_phase;mapping=probably_equivalent` |

## Certification Overhead by Qubit Width

Overhead ratio is `(transform_seconds + qcec_seconds) / baseline_seconds`.
Matrix cross-check (`check_by_matrix`, enabled up to 8 qubits) is reported separately.

| Qubits | Runs (PASS/Total) | Median Transform (s) | Median QCEC (s) | Median Matrix (s) | Max Matrix (s) | Median (T+Q)/Base | Worst (T+Q)/Base | Worst Circuit |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 3 | 12/12 | 0.0109 | 0.0052 | 0.0010 | 0.0017 | 3.27x | 3.71x | `ghz_3q` (heavy_hex, L1) |
| 4 | 60/60 | 0.0245 | 0.0482 | 0.0081 | 0.0554 | 9.55x | 27.74x | `vqe_su2_4q` (line, L0) |
| 5 | 36/36 | 0.0176 | 0.0279 | 0.0056 | 0.0231 | 5.89x | 15.03x | `qpeinexact_5q` (heavy_hex, L1) |
| 6 | 24/24 | 0.0315 | 0.0440 | 0.0253 | 0.0565 | 8.49x | 20.87x | `qft_6q` (grid, L0) |
| 8 | 12/12 | 0.0118 | 0.0068 | 0.0266 | 0.0966 | 3.41x | 10.62x | `ghz_8q` (line, L1) |
| 10 | 96/96 | 0.0304 | 0.0845 | 0.0000 | 0.0000 | 13.83x | 835.12x | `qaoa_10q` (line, L0) |
| 12 | 90/96 | 0.0305 | 0.1041 | 0.0000 | 0.0000 | 15.99x | 2714.41x | `qaoa_12q` (grid, L0) |
| 14 | 60/60 | 0.0297 | 0.0740 | 0.0000 | 0.0000 | 10.65x | 48.55x | `graphstate_14q` (grid, L0) |
| 16 | 60/60 | 0.0322 | 0.0938 | 0.0000 | 0.0000 | 11.43x | 78.59x | `graphstate_16q` (grid, L0) |

## Quality vs Plain Qiskit One-Shot Baseline (PASS Runs)

Ratios are `staged / baseline` (values `< 1.00` mean staged lowering is better; `> 1.00` mean staged lowering is worse).

| Target | Opt | PASS Runs | Median 2Q Ratio | Worst 2Q Ratio | Worse 2Q Count | Median Depth Ratio | Worst Depth Ratio | Worse Depth Count |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| line | 0 | 38 | 1.000 | 1.000 | 0 | 1.000 | 1.052 | 1 |
| line | 1 | 38 | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| line | 2 | 37 | 1.000 | 1.000 | 0 | 1.000 | 1.191 | 3 |
| line | 3 | 37 | 1.000 | 1.000 | 0 | 1.000 | 1.191 | 3 |
| grid | 0 | 38 | 1.000 | 1.000 | 0 | 1.000 | 1.062 | 3 |
| grid | 1 | 38 | 1.000 | 1.000 | 0 | 1.000 | 1.035 | 1 |
| grid | 2 | 37 | 1.000 | 1.070 | 1 | 1.000 | 1.092 | 3 |
| grid | 3 | 37 | 1.000 | 1.105 | 3 | 1.000 | 1.074 | 4 |
| heavy_hex | 0 | 38 | 1.000 | 1.000 | 0 | 1.000 | 1.023 | 4 |
| heavy_hex | 1 | 38 | 1.000 | 1.000 | 0 | 1.000 | 1.000 | 0 |
| heavy_hex | 2 | 37 | 1.000 | 1.064 | 2 | 1.000 | 1.233 | 6 |
| heavy_hex | 3 | 37 | 1.000 | 1.107 | 5 | 1.000 | 1.138 | 7 |

### Worst Two-Qubit Regressions vs Baseline

| Circuit | Target | Opt | Staged 2Q | Baseline 2Q | Ratio | Staged Depth | Baseline Depth |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `qpeinexact_5q` | heavy_hex | 3 | 31 | 28 | 1.107x | 52 | 50 |
| `wstate_10q` | grid | 3 | 21 | 19 | 1.105x | 63 | 62 |
| `qpeexact_12q` | heavy_hex | 3 | 242 | 221 | 1.095x | 251 | 231 |
| `wstate_14q` | heavy_hex | 3 | 30 | 28 | 1.071x | 89 | 88 |
| `qpeexact_10q` | grid | 2 | 137 | 128 | 1.070x | 166 | 152 |
| `qpeexact_12q` | heavy_hex | 2 | 234 | 220 | 1.064x | 250 | 233 |
| `wstate_12q` | heavy_hex | 3 | 34 | 32 | 1.062x | 78 | 73 |
| `qpeexact_10q` | grid | 3 | 137 | 130 | 1.054x | 160 | 149 |

## Mutation Testing (Single-Gate Faults After Mapping, Opt Level 2)

- Total `(circuit, target)` cases: `114`
- Reached `mapping` stage and mutated: `114` (failed before mapping: `0`)
- Rejected after mutation: **114 / 114**
- Escapes: **0**

| Fault Type | Tested | Rejected | Escaped |
| --- | ---: | ---: | ---: |
| `extra_x` | 29 | 29 | 0 |
| `extra_small_rz` | 29 | 29 | 0 |
| `dropped_gate` | 28 | 28 | 0 |
| `swapped_cx` | 28 | 28 | 0 |

## Sequential vs Default Parallel QCEC (End-to-End Pairs)

- End-to-end circuit pairs checked with default `qcec.verify(a, b)` (no options): `450`
- `no_information` count: **0**
- Disagreements with sequential QCEC: **0**
- Total default parallel QCEC time: `5.223s`
- Default parallel verdict distribution: `{'equivalent': 48, 'equivalent_up_to_global_phase': 402}`
