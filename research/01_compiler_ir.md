# 01 — Compiler frameworks and intermediate representations (as of 24 Dec 2026)

Scope: choosing the "underlying compiler" spine, secondary backends, and canonical on-disk IR for qtm_synth. Versions and dates come from PyPI JSON metadata collected today, unless another source is linked. (The GitHub REST API rate-limited this sandbox, so star counts come from the repo pages.)

## What changed in 2025-2026 (the important deltas)

- Qiskit removed pulse completely. Qiskit 2.0 removed `qiskit.pulse` "without replacement", along with calibrations in `Target`/`DAGCircuit` ([Qiskit 2.0 migration guide](https://quantum.cloud.ibm.com/docs/en/guides/qiskit-2.0), [2.0 release notes](https://quantum.cloud.ibm.com/docs/en/api/qiskit/release-notes/2.0)). Pulse level now has to come from somewhere else.
- Qiskit is becoming a C/Rust compiler library. Release 2.6 (Oct 2026) adds a C pass-manager framework (`QkPassManager`, vtable-defined passes, typed `QkIrHandle` so a pipeline can lower through several IRs with type checks), QPY from C, and custom operations defined from C ([IBM Qiskit 2.6 summary](https://www.ibm.com/quantum/blog/qiskit-2-6-release-summary/md)). The C API is still marked experimental and "might change between minor version releases" ([Qiskit C API docs](https://quantum.cloud.ibm.com/docs/en/api/qiskit-c)). Its DAG-level transpiler passes are listed in the [C transpiler pass reference](https://quantum.cloud.ibm.com/docs/en/api/qiskit-c/qk-transpiler-passes). The latest release is 2.6.3 ([release notes](https://quantum.cloud.ibm.com/docs/en/api/qiskit/release-notes/2.6)).
- tket2 has been renamed tket. The HUGR-based rewrite now ships as `tket` (Rust crate v0.23.3), while the C++ codebase is called "pytket / legacy tket" ([tket2 DEVELOPMENT.md](https://github.com/quantinuum/tket2/blob/main/DEVELOPMENT.md), [crates.io tket](https://crates.io/crates/tket/0.23.3)). The repos moved to the `Quantinuum` GitHub org ([hugr repo](https://github.com/quantinuum/hugr)). Quantinuum's Helios stack is Guppy → HUGR → TKET2, with QIR as the route for Microsoft and NVIDIA software ([Quantinuum ORNL training, Jan 2026](https://www.olcf.ornl.gov/wp-content/uploads/Helios_NGStack.pdf)).
- PennyLane 2.0 entered open beta on 16 Dec 2026. It is a single pipeline where Catalyst `qjit` compiles everything, with resource estimation folded into compilation and a `Backline` device for heterogeneous QEC execution ([PennyLane blog](https://www.pennylane.ai/blog/2026/12/pennylane2-release-2.0.0b1), [GitHub v2.0.0b1](https://github.com/PennyLaneAI/pennylane/releases/tag/v2.0.0b1), [Backline API](https://docs.pennylane.ai/en/v2.0.0b1/code/api/pennylane2.Backline.html)). PennyLane "Classic" stays at v0.45.1.
- CUDA-Q Logical (Sep 2026) adds an open FTQC orchestration layer that co-designs algorithm, code, and architecture ([NVIDIA press release](https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Expands-Open-Source-CUDA-Q-Platform-for-Fault-Tolerant-Quantum-Computing/)). It sits close to qtm_synth's "design a quantum computer" goal.
- jeff is a new Unitary Foundation interchange format: binary Cap'n Proto, value-semantic dataflow, structured control flow. It comes from Quantinuum, Xanadu, MQSC, and TUM, and has an MLIR dialect ([jeff repo](https://github.com/unitaryfoundation/jeff), [spec](https://github.com/unitaryfoundation/jeff/blob/main/docs/spec.md), [jeff-mlir](https://github.com/unitaryfoundation/jeff-mlir)). The repo has 68 stars, so it is still young.
- OpenQASM 3.1.0 is the current spec; it adds `switch` ([3.1.0 release](https://github.com/openqasm/openqasm/releases/tag/spec/v3.1.0)). OpenPulse is "still in active development and is liable to change" ([OpenPulse grammar](https://openqasm.com/versions/3.0/language/openpulse.html)).
- QIR profiles have settled into Base / Adaptive RI / RIF / Adaptive (loops, repeat-until-success) / Unrestricted ([Microsoft QIR profiles](https://learn.microsoft.com/en-us/azure/quantum/quantum-computing-target-profiles)).
- New MLIR FTQC work: an open-source "FTQC" MLIR dialect (ORNL, Nov 2026) types logical qubits, syndromes, magic states, and Pauli frames as SSA values. It has 31 ops and 18 passes, and emits OpenQASM 3, QIR, Stim, and IQM native code ([arXiv 2611.13301](https://arxiv.org/html/2611.13301)).

## Comparison table

| Framework | License | Latest (date) | Core lang | Levels covered | Dynamic circuits | Pulse | Embeddability for an LLM agent |
|---|---|---|---|---|---|---|---|
| Qiskit SDK | Apache-2.0 ([PyPI](https://pypi.org/project/qiskit/)) | 2.6.3 (2026-12-03) | Rust core, Python + C API | logical → routed/native (transpiler, `Target`) | yes (control flow, OpenQASM 3) | removed in 2.0 ([guide](https://quantum.cloud.ibm.com/docs/en/guides/qiskit-2.0)) | Excellent: largest API surface, stable Python, C pass manager ([2.6](https://www.ibm.com/quantum/blog/qiskit-2-6-release-summary/md)) |
| tket (HUGR) + Guppy | Apache-2.0 ([hugr](https://github.com/quantinuum/hugr)) | tket crate 0.23.3; guppylang 1.3.0 (2026-12-07); hugr-py 0.18.10 (2026-12-15) | Rust + Python | high-level typed program → optimised HUGR | first-class (loops, RUS) ([Helios deck](https://www.olcf.ornl.gov/wp-content/uploads/Helios_NGStack.pdf)) | no | Good. Fast-moving APIs; deprecated APIs were removed in 0.23 ([changelog](https://raw.githubusercontent.com/Quantinuum/tket2/main/tket/tket-rs/CHANGELOG.md)) |
| pytket (legacy) | Apache-2.0 | 2.18.6 (2026-12-16) | C++/Python | logical → native, many vendor extensions | limited | no | Good, but now the legacy line ([DEVELOPMENT.md](https://github.com/quantinuum/tket2/blob/main/DEVELOPMENT.md)) |
| Cirq | Apache-2.0 | 1.8.0 (2026-12-15) | Python | circuit/device (Google) | yes | no | Good. Adds Willow105 device data and preview FT hooks ([v1.8.0](https://github.com/quantumlib/Cirq/releases/tag/v1.8.0)) |
| PennyLane + Catalyst | Apache-2.0 | PL 0.45.1 / 2.0.0b1; catalyst 0.15.0 (2026-05-12) | Python + MLIR/C++ | algorithm → resource estimate → QEC execution ([blog](https://www.pennylane.ai/blog/2026/12/pennylane2-release-2.0.0b1)) | yes (qjit) | no | Strong for FTQC resources; 2.0 is beta |
| CUDA-Q | Apache-2.0 ([repo](https://github.com/NVIDIA/cuda-quantum)) | cudaq 0.17.0 (2026-11-16) | C++/Python, MLIR (Quake) | kernel → Quake → QIR/QASM ([IR docs](https://nvidia.github.io/cuda-quantum/latest/using/extending/cudaq_ir.html)); FT via CUDA-Q Logical | yes | no | Good. Experimental `CompileTarget` custom pipelines ([docs](https://nvidia.github.io/cuda-quantum/latest/using/extending/compiler/compile_targets.html)); the repo even ships `skills/` and `llms.txt` |
| Microsoft QDK (Q#) | MIT ([PyPI](https://pypi.org/project/qdk/)) | qdk 1.35.0 (2026-12-10) | Rust/Python | Q# + OpenQASM compile, simulate, resource-estimate; QIR profiles | yes (Adaptive) | no | Good. One Python entry point with Qiskit/Cirq interop |
| Qrisp | EPL-2.0 OR GPL-2.0+CPE | 0.9.10 (2026-10-17) | Python + JAX (Jasp) | typed high-level (QuantumModulus, Shor) → circuit; QIR via Catalyst ([Jaspr](https://www.qrisp.eu/reference/Jasp/Jaspr.html)) | yes (Jasp real-time) ([Jasp](https://qrisp.eu/reference/Jasp/index.html)) | no | Very good as an algorithm frontend; targets IBM/IQM/AQT through QASM ([repo](https://github.com/eclipse-qrisp/Qrisp)) |

Interchange formats:

| Format | Nature | Status | Role for qtm_synth |
|---|---|---|---|
| OpenQASM 3.1 | human-readable text, control flow, `defcal` pulse hook | stable spec ([3.1.0](https://github.com/openqasm/openqasm/releases/tag/spec/v3.1.0)); pure-Python parser exists ([openqasm 3.0.2](https://pypi.org/project/openqasm/)) | Canonical on disk |
| QIR (LLVM) | low-level executable, profile-based | widely emitted (QDK, CUDA-Q, Qrisp, MQT) ([MQT QIR](https://mqt.readthedocs.io/projects/core/latest/qir/index.html)) | Execution/export target |
| HUGR | hierarchical typed graph, Quantinuum-native | active, Apache-2.0 | Structured-program IR inside the Quantinuum path |
| jeff | binary Cap'n Proto, compiler-to-compiler | young ([repo](https://github.com/unitaryfoundation/jeff)) | Watch; adopt as a cross-compiler bridge later |
| MLIR dialects (Quake, Catalyst, FTQC, jeff-mlir) | in-memory compiler IRs | fragmented ([arXiv 2611.13301](https://arxiv.org/html/2611.13301)) | Do not standardise on any one yet |

## Recommendation (ranked)

1. Primary spine: Qiskit SDK 2.6.x. It is Apache-2.0 and has the most mature logical → native lowering (layout, routing, `Target`-driven synthesis). It also has the deepest documentation and training data for an LLM to drive, and a new C pass manager with typed multi-IR lowering. That pass manager is effectively the hook qtm_synth needs for its own levels without forking. qtm_synth passes should be written against Qiskit's Python `PassManager` now; the C API can wait until it stabilises.
2. Secondary backends and frontends:
   - Qrisp as the "algorithm → logical circuit" frontend for arithmetic-heavy requests like "Shor's algorithm" (its README shows modular multiplication in a few lines). It should sit behind a process/API boundary because of EPL-2.0.
   - Guppy/HUGR/tket for dynamic and structured programs, and the Quantinuum target.
   - CUDA-Q (including Logical) for the FT/QEC design layer and GPU execution.
   - QDK for QIR emission and resource estimation.
   - pytket and Cirq as peephole optimisers and vendor adapters.
3. Canonical on-disk format: OpenQASM 3.1 text, plus a qtm_synth JSON sidecar for design metadata (target, QEC code, layout, provenance). Every candidate stack can read or emit it, and LLMs can read, write, and diff it. QIR (Adaptive profile) is a generated artifact, never the source of truth. HUGR and jeff are read/write adapters.
4. Custom multi-level IR on MLIR/xDSL: defer. xDSL is healthy (0.80.0, 2026-12-18, Apache-2.0 WITH LLVM-exception), but the quantum MLIR dialects are split across Quake, Catalyst, FTQC, and jeff-mlir. jeff is explicitly trying to be the neutral layer between them. Revisit after the MVP (around 6 months in). If the sidecar plus Qiskit passes can no longer express QEC/layout levels, adopt jeff-mlir or the ORNL FTQC dialect rather than writing a new one.

## Top 3 risks

1. Pulse/device-layout gap: Qiskit dropped pulse, and OpenPulse is unstable. The bottom of the stack (pulses, physical layout) needs a separate tool, which is not covered in this slice.
2. API churn: the Qiskit C API is experimental, tket removed APIs in 0.23, and PennyLane 2.0 is beta. Pin versions and wrap every framework behind a qtm_synth adapter interface.
3. OpenQASM 3 cannot represent QEC structure (logical qubits, syndromes, magic states) natively. The sidecar may grow into an ad-hoc IR, which is the trigger to adopt jeff/MLIR.

## Unverified / open questions

- GitHub star and push-date numbers for Qiskit, Cirq, and CUDA-Q (the API was rate-limited); PyPI dates were used instead.
- Exact per-vendor hardware coverage of CUDA-Q 0.17 ([ANL slides](https://extremecomputingtraining.anl.gov/wp-content/uploads/sites/96/2025/07/Yuri-Alexeev-Accelerated-Quantum-Supercomputing_ATPESC-2025.pdf) say "all major QPU vendors"; not checked per vendor).
- Whether Qiskit has a 2027 roadmap item that reintroduces any pulse/IR layer.
- The ORNL FTQC dialect's license and repository were not checked.
- Qrisp's dual license (EPL-2.0 or GPL-2.0 with Classpath exception) was read from PyPI metadata; it needs legal review before vendoring.
