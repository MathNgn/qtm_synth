# Feasibility spike: verified compilation of two three-qubit designs

**Proceed with a small compiler core, not a single environment containing every engine.** On Linux x86-64, CPython 3.14.8, all eight compilations of GHZ and a three-bit marked-state search passed equivalence checks. This is a local experiment, not a benchmark of competing engines. Package links below identify the releases; all measurements and error excerpts come from the accompanying spike rather than vendor claims.

## Reproduce

From the spike directory, run the following commands. The 144-line `spike.py` writes measured OpenQASM 3 and JSON sidecars in `results/`; the 39-line test file uses temporary output directories. The second environment deliberately reproduces the conflict; do not use it to run the pipeline.

```bash
python3.14 -m venv core
core/bin/pip install -r requirements.txt
core/bin/pip check
core/bin/python spike.py
core/bin/pytest -q
python3.14 -m venv bench
bash install.sh bench | tee bench/results
bench/bin/pip check
```

Actual core output:

```text
No broken requirements found.
.....                                                                    [100%]
5 passed in 1.68s
```

## Installation evidence

Pip 26.2.1 installed each package sequentially with `--prefer-binary`. All commands returned zero. Timings include dependencies not yet installed, use a partially warm cache, and exclude version queries. I discarded an initial shell-clock run with inconsistent units, reran in a new venv using a monotonic timer, and checked imports independently in the mixed setup. Import success is not functional validation.

| Package | Installed | Seconds | Observed status |
|---|---:|---:|---|
| [qiskit](https://pypi.org/project/qiskit/) | 2.6.3 | 9.432 | Core passes |
| [qiskit-aer](https://pypi.org/project/qiskit-aer/) | 0.18.4 | 1.211 | Core passes |
| [mqt.qcec](https://pypi.org/project/mqt-qcec/3.12.1/) | 3.12.1 | 0.627 | Core passes; mixed import fails |
| [pytest](https://pypi.org/project/pytest/) | 9.2.0 | 2.649 | Core tests pass |
| [pytket](https://pypi.org/project/pytket/) | 2.18.6 | 15.395 | Imports |
| [bqskit](https://pypi.org/project/bqskit/) | 1.2.1 | 3.962 | Imports |
| [mqt.ddsim](https://pypi.org/project/mqt.ddsim/) | 2.7.0 | 2.874 | Imports; breaks QCEC |
| [pyzx](https://pypi.org/project/pyzx/) | 0.10.9 | 4.968 | Imports |
| [stim](https://pypi.org/project/stim/) | 1.16.0 | 0.907 | Imports |
| [pymatching](https://pypi.org/project/pymatching/) | 2.4.0 | 9.208 | Imports |
| [qualtran](https://pypi.org/project/qualtran/) | 0.7.0 | 53.778 | Imports |
| [qrisp](https://pypi.org/project/qrisp/0.8.2/) | 0.8.2 | 19.807 | Older compatible version imports |

[Qrisp 0.9.10](https://pypi.org/project/qrisp/) was skipped: explicitly asking pip for it returned `0.9.10 Requires-Python >=3.11,<3.14`. Test that adapter on Python 3.13 separately. Installing DDSIM silently replaced the core library from QCEC's perspective; pip printed a warning but exited successfully. A simultaneous dry run with both versions pinned correctly refused the combination. Actual excerpts from that dry run and the subsequent mixed-environment import:

```text
    mqt-ddsim 2.7.0 depends on mqt-core~=3.11.0
    mqt-qcec 3.12.1 depends on mqt-core~=3.12.0
ImportError: libmqt-core-dd.so.3.12: cannot open shared object file: No such file or directory
```

## What the pipeline proved

The stub recognizes “3-qubit GHZ state” and “Grover search for |101> on 3 qubits” and validates the three-bit target before building a two-iteration search. Both designs start on wires 0, 1, 2 of a four-wire bidirectional line or a star induced by nodes 1, 2, 10, 14 in Qiskit’s distance-three heavy-hex graph. Fixed placement deliberately exercises routing; these are not best possible layouts. The transpiler and Aer use seed 19. Depth excludes measurement; CX is the only two-qubit gate in the requested CX/RZ/SX/X basis. T includes inverse T from a separate logical H/X/CX/T/T† decomposition, not a physical fault-tolerant estimate.

| Design | Target / level | Depth | CX | T | QCEC | Ideal counts / 4096 |
|---|---|---:|---:|---:|---|---|
| GHZ | line 0 | 8 | 5 | 0 | phase | 000:2069, 111:2027 |
| GHZ | line 3 | 8 | 5 | 0 | phase | 000:2069, 111:2027 |
| GHZ | star 0 | 8 | 8 | 0 | phase | 000:2069, 111:2027 |
| GHZ | star 3 | 8 | 5 | 0 | phase | 000:2069, 111:2027 |
| Grover | line 0 | 150 | 54 | 28 | phase | 101:3891 |
| Grover | line 3 | 110 | 38 | 28 | phase | 101:3891 |
| Grover | star 0 | 150 | 54 | 28 | phase | 101:3900 |
| Grover | star 3 | 106 | 40 | 28 | exact | 101:3900 |

“Phase” means equivalent up to global phase, accepted for these standalone examples. “Exact” means QCEC returned `equivalent`. Grover’s lower-depth optimized target was not its lowest-CX target. Preserve both metrics rather than claiming a universally best target.

### Stage timings

Single-run elapsed milliseconds including first-call overhead, excluding interpreter startup, imports and JSON serialization. Emit includes writing QASM. These numbers diagnose integration cost; do not use them to predict larger workloads.

| Design / target / level | Parse | Build | T count | Lower | Verify | Aer | Emit |
|---|---:|---:|---:|---:|---:|---:|---:|
| GHZ line 0 | .003 | .163 | 39.758 | 14.816 | 27.991 | 12.662 | 1.113 |
| GHZ line 3 | .003 | .067 | 4.757 | 32.130 | 10.033 | 4.485 | .678 |
| GHZ star 0 | .002 | .063 | 1.689 | 7.361 | 8.351 | 4.965 | .675 |
| GHZ star 3 | .002 | .063 | 1.575 | 8.754 | 7.003 | 4.498 | .580 |
| Grover line 0 | .116 | .249 | 1.780 | 3.973 | 14.587 | 5.696 | 2.402 |
| Grover line 3 | .010 | .167 | 1.997 | 14.672 | 24.533 | 5.175 | 1.953 |
| Grover star 0 | .010 | .171 | 2.034 | 3.224 | 16.102 | 5.528 | 2.198 |
| Grover star 3 | .009 | .166 | 1.977 | 14.561 | 10.812 | 4.871 | 1.780 |

## Recommendation and risks

1. **Adopt Qiskit, QCEC and Aer first.** The hardest part was preserving output meaning across routing. Pad the reference with an idle wire, undo the final permutation only on the verification copy and map measurements separately. Compare QCEC enum names, not formatted strings. Tests also exercise an asymmetric target (001), topology, gate set, invalid inputs and an intentionally corrupted circuit.
2. **Add a typed intent interface next.** A real model should propose versioned JSON selecting approved blocks, never executable Python. Require unambiguous bit order and resource limits. Validate against independent behavioral tests, return structured diagnostics for one bounded repair, then ask for clarification or fail closed. Equivalence alone cannot catch a wrong reference design.
3. **Defer optional engines to isolated workers.** Require locked dependencies, import smoke tests and integration fixtures before advertising an adapter. The three main risks are binary dependency drift, wire-order bugs hidden by symmetric examples, and accepting a correct compilation of the wrong intent.

## Unverified / open questions

No LLM, noisy hardware, pulse layer, QEC implementation, QASM re-import, or large-design performance was tested. The next acceptance test should re-import the emitted file through an independent consumer and compare logical output distributions.
