# MQT Bench Certified Lowering Suite

This directory generates and runs a target-independent subset of
[MQT Bench](https://mqt.readthedocs.io/projects/bench/stable/) circuits through
`qtm_synth.lower.lower_circuit` and compares against a plain Qiskit `transpile`
baseline (same target coupling graph, basis gates, optimization level, and seed,
without equivalence certification).

## Why Two Virtual Environments Are Required

As of December 2026:

- [`mqt-qcec` 3.12.1](https://pypi.org/project/mqt-qcec/) (and its
  [`main` branch `pyproject.toml`](https://raw.githubusercontent.com/munich-quantum-toolkit/qcec/main/pyproject.toml),
  `3.12.2.dev0`) pins `mqt-core~=3.12.0` against the `3.12` C++ shared library ABI.
- [`mqt-bench` 2.4.0](https://pypi.org/project/mqt-bench/) requires
  `mqt-core>=4.2` ([MQT Bench 2.4.0 Upgrade Guide](https://mqt.readthedocs.io/projects/bench/stable/UPGRADING.html)),
  resolving to [`mqt-core` 4.3.0](https://pypi.org/project/mqt-core/).

Because no `mqt-qcec` release is compatible with `mqt-core 4.x` yet, circuit
generation (`generate.py`) runs in a small isolated environment (`venv_bench`,
289 MB) and writes OpenQASM 2 files plus a SHA-256 `manifest.json`. Benchmark
execution (`run.py`) runs in the shared `qtm_synth` environment with `mqt.qcec`
3.12.1.

## Committed Circuit Suite (`circuits/`)

`generate.py` uses `mqt.bench` 2.4.0 at `BenchmarkLevel.ALG` (`alg`) with
deterministic parameter seeding (`seed=42`) to write 38 circuits spanning 3 to
16 qubits across 11 algorithms:

- Small suite (3–8 qubits, 12 circuits): `ghz_3q`, `ghz_8q`, `dj_5q`, `qft_4q`,
  `qft_6q`, `qpeexact_4q`, `qpeinexact_5q`, `grover_4q`, `qaoa_4q`, `wstate_5q`,
  `graphstate_6q`, `vqe_su2_4q`.
- Wider scaling suite (10, 12, 14, 16 qubits, 26 circuits):
  - `ghz`, `dj`, `graphstate`, `wstate`, and `cdkm_ripple_carry_adder` (`cdkm_adder_*`) at 10, 12, 14, and 16 qubits;
  - `qft`, `qpeexact`, and `qaoa` at 10 and 12 qubits.

`circuits/manifest.json` records `mqt-bench`, `mqt-core`, `qiskit`, and Python
versions, per-circuit parameters, gate counts, and SHA-256 hashes of every QASM
file.

## Reproducing

Regenerate circuits (only needed if changing the suite):

```bash
.venv-bench/bin/python bench/mqt_bench/generate.py
```

Run the full benchmark matrix (38 circuits x 3 targets `line`, `grid`,
`heavy_hex` x 4 optimization levels `0..3` = 456 runs), plus post-mapping
single-gate mutation testing (114 cases at opt level 2) and default parallel
QCEC comparison on all end-to-end pairs:

```bash
python bench/mqt_bench/run.py --timeout 10.0
```

`run.py` verifies every file's SHA-256 hash against `manifest.json`, loads each
circuit with `qiskit.qasm2.LEGACY_CUSTOM_INSTRUCTIONS`, strips measurements,
barriers, resets, and classical registers (recording the stripped counts in the
JSON output), and runs both plain Qiskit `transpile` and `qtm_synth.lower.lower_circuit`.
Transform time, QCEC time, and matrix cross-check time (`<=8q`) are reported
separately, with `cert_overhead_ratio = (transform_seconds + qcec_seconds) / baseline_seconds`.

Any stage or end-to-end verdict other than `equivalent`,
`equivalent_up_to_global_phase`, or `equivalent_up_to_phase` (including
`no_information`, `probably_equivalent`, `not_equivalent`, timeout, or
exception) is recorded as `FAIL` and kept in the results—never dropped.

## Measured Results

Command:

```bash
python bench/mqt_bench/run.py --timeout 10.0
```

Summary (full tables in `bench/results/SUMMARY.md`):

- **450 / 456 PASS** (`6 FAIL`, all on `qaoa_12q` hitting the 10s QCEC timeout with `probably_equivalent`)
- Total time: transform `14.056s`, QCEC `340.727s`, matrix cross-check (`<=8q`) `2.079s`, plain Qiskit baseline `5.095s`
- Mutation testing (opt level 2, post-mapping): **114 / 114 rejected, 0 escapes**
- Default parallel QCEC (`qcec.verify(a, b)` with no options, 450 end-to-end pairs): **`0` `no_information`, `0` disagreements** (`5.223s` total)
- Full outputs: `bench/results/SUMMARY.md`, `bench/results/mqt_bench_results.json`,
  `bench/results/mqt_bench_results.csv`, `bench/results/mqt_bench_results.md`,
  `bench/results/mutation_results.json`, and `bench/results/parallel_qcec_results.json`.
