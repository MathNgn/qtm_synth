# Metriq Export for qtm_synth Benchmarks

This directory converts `bench/results/mqt_bench_results.json` into a locally
validated JSON payload matching the current
[Metriq](https://metriq.info/) (`metriq-data`) record structure. It never
uploads anything and requires no credentials.

## What Metriq Currently Is (Late 2026)

In 2026, Unitary Foundation replaced the legacy PapersWithCode-style REST
submission workflow (`metriq-api` / `metriq-client`) with a three-repository
platform ([Unitary Foundation announcement](https://unitary.foundation/posts/2026_metriq_platform/),
[Metriq paper arXiv:2603.08680](https://arxiv.org/html/2603.08680),
[Metriq Platform repo](https://github.com/unitaryfoundation/metriq)):

1. [`unitaryfoundation/metriq-gym`](https://github.com/unitaryfoundation/metriq-gym):
   Python benchmark runner where each benchmark has a Draft 2020-12 JSON Schema
   for parameters (`metriq_gym/schemas/*.schema.json`).
2. [`unitaryfoundation/metriq-data`](https://github.com/unitaryfoundation/metriq-data):
   GitHub-hosted JSON dataset of benchmark result records submitted via pull
   request (`mgym job upload`).
3. [`unitaryfoundation/metriq-web`](https://github.com/unitaryfoundation/metriq-web):
   Public dashboard at [metriq.info](https://metriq.info/) that renders
   aggregated data from `metriq-data`.

Each file in `metriq-data` is a JSON array of result records documented in the
[Metriq Platform guide](https://unitaryfoundation.github.io/metriq-gym/getting-started/metriq-platform/)
and the [`metriq-data` README](https://raw.githubusercontent.com/unitaryfoundation/metriq-data/main/README.md),
containing `app_version`, `timestamp` (ISO 8601 UTC `+00:00`), `suite_id`,
`job_type`, `outcome` (`completed`, `error`, `unsupported`, or
`not_applicable`), `results` (plain numbers or `{value, uncertainty}` objects,
or `null` on non-completed runs), `platform`, and `params`.

## Why Our Metrics Do Not Fit Any Existing Metriq Task

Plainly: **no existing Metriq benchmark matches certified quantum circuit
lowering.**

All current benchmarks listed in the
[Metriq-Gym Benchmarks Overview](https://unitaryfoundation.github.io/metriq-gym/benchmarks/overview/)
— Mirror Circuits, EPLG, BSEQ, WIT, LR-QAOA, QML Kernel, QED-C Benchmarks,
CLOPS, GHZ (experimental), and QAT OLE — evaluate **quantum hardware or
simulator execution** (fidelity, expectation values, CHSH violation, or shot
throughput). None evaluate **classical compilation plus formal equivalence
certification** (circuit depth, two-qubit gate count, lowering time, QCEC
verification time, certification pass/fail verdict).

In addition, the [`metriq-data` dataset scope policy](https://raw.githubusercontent.com/unitaryfoundation/metriq-data/main/README.md)
states that:

- `metriq-gym` is currently the only supported upload path;
- passing schema validation alone is not sufficient for inclusion;
- new execution paths or targets must be proposed via a GitHub issue and
  approved by maintainers before opening a data PR.

### What Would Need to Be Proposed Upstream

To submit `qtm_synth` compiler-certification results to Metriq, Alan would need
to open an issue on `unitaryfoundation/metriq-gym` and
`unitaryfoundation/metriq-data` proposing:

1. A new benchmark protocol and Draft 2020-12 parameter schema (e.g.
   `qtm_synth_certified_lowering`, or a general `compiler_certification` task)
   following [Adding New Benchmarks](https://unitaryfoundation.github.io/metriq-gym/development/adding-benchmarks/).
2. A compiler/target platform convention (since `platform.device` currently
   represents a QPU or simulator rather than a logical-to-physical compiler +
   coupling-graph target).
3. Scoring directionality in `scripts/scoring.json` (e.g. lower-is-better for
   `two_qubit_after` and `cert_overhead_ratio`, gated on `certified_pass == 1.0`).

## Usage

Generate, validate, and print the exact payload that would be submitted (no
network calls, no credentials):

```bash
python bench/metriq/export.py
```

Write `bench/results/metriq_export.json` quietly:

```bash
python bench/metriq/export.py --quiet
```
