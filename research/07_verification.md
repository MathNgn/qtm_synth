# 07 — Verification, Equivalence Checking and Formal Methods for qtm_synth

Status as of 24 Dec 2026. Assumptions: qtm_synth uses OpenQASM 3 / Qiskit `QuantumCircuit` as its exchange format and Python as the main language. The project lead already works in Lean 4 with Mathlib. The team is 1–3 people.

## Key finding

Every LLM output and every lowering pass can be checked automatically today, using permissive-license tools that are still maintained. Machine-checked proofs exist only for small, hand-picked blocks. The surprise of 2026 is how fast Lean has moved. Several Lean quantum libraries have merged into one ecosystem. Lean-QEC now gives machine-checked code-distance certificates. AI provers (Aristotle, AlphaProof Code, open models) now produce Lean proofs at industrial scale. Coq/Rocq still holds the only end-to-end verified Shor.

## Equivalence checkers (T2 workhorses)

- **MQT QCEC** is the primary checker. Version 3.12.1 was released on PyPI on 24 Dec 2026 ([PyPI](https://pypi.org/project/mqt-qcec/)), under the [MIT license](https://github.com/munich-quantum-toolkit/qcec/blob/main/LICENSE). It runs several engines together: decision diagrams (DD), alternating DD, simulation-based falsification and ZX rewriting. It also handles approximate equivalence via the Hilbert–Schmidt distance, `verify_compilation()` with layout permutations and measurements, symbolic parameters, and partial equivalence with ancillas or garbage qubits ([PyPI](https://pypi.org/project/mqt-qcec/)). This covers almost every pass in a lowering pipeline.
- **PyZX** ([Apache-2.0](https://github.com/zxcalc/pyzx)) and **QuiZX**, its Rust port ([Apache-2.0, crates.io](https://github.com/zxcalc/quizx)), rewrite circuits with ZX calculus. Reducing `C1·C2†` to the identity proves the two circuits equal. If the reduction fails, the result is inconclusive, not a proof of difference.
- **Feynman `feynver`** ([BSD-3](https://github.com/meamy/feynman)) checks equivalence with path sums and allows different ancillas. It only reads the `.qc` format and is written in Haskell, which makes it hard to package ([README](https://github.com/meamy/feynman/blob/master/README.md)).
- **SliQEC** checks full and partial equivalence with BDDs, but supports a fixed Clifford+T/Toffoli gate set and has only 25 commits ([GitHub](https://github.com/NTU-ALComLab/SliQEC)). It is research-grade.
- **AutoQ 2.0** checks Hoare triples `{P} C {Q}` over sets of pure states using tree automata, taking OpenQASM 3 input ([GitHub](https://github.com/fmlab-iis/AutoQ)). The artifact verified a 40-qubit circuit ([Zenodo/ACM](https://dl.acm.org/do/10.5281/zenodo.7811406/full)). It is useful for specification-level checks such as "this oracle marks exactly these states", which equivalence checking cannot express.
- **Qiskit `Operator.equiv`** compares dense matrices up to global phase ([IBM docs](https://quantum.cloud.ibm.com/docs/en/api/qiskit/1.0/qiskit.quantum_info.Operator)). It is fine for small unit tests (roughly ≤12 qubits, my estimate) and not more.
- **Shallow circuits:** Yu–Trinh–Reps give a decision procedure that is linear in qubit count for constant-depth circuits. Their 100-qubit, depth-3 checks took seconds ([ADS](https://ui.adsabs.harvard.edu/abs/arXiv:2504.01558)). This is worth tracking for QEC syndrome rounds.

## Testing and assertion frameworks (T1)

- **QuCheck** brings property-based testing to Qiskit. With three properties it reached mutation scores of 0.90–0.92 on 2–10-qubit programs ([arXiv 2503.22641](https://arxiv.org/abs/2503.22641)).
- **Muskit** generates gate-level mutants for Qiskit programs. It is [AGPL-3.0](https://github.com/Simula-COMPLEX/muskit), so use it only as an external CI tool and do not link it into the codebase.
- **Statistical assertions** (Huang & Martonosi) check classical, superposition or entangled states with statistical tests on measurement samples ([arXiv 1905.09721](https://arxiv.org/abs/1905.09721)). They suit hardware or noisy runs, where no unitary is available.
- **Closest prior art for an LLM front end:** OrcheQ (ORNL, Dec 2026) is an 8-agent system that goes from natural language to verified, simulated circuits. Its "verifier" is LLM-based: semantic similarity plus an LLM critique, with F1 = 0.70 ([arXiv 2612.35827](https://arxiv.org/abs/2612.35827)). That weakness is exactly what qtm_synth's formal ladder would fix. AG-CoT shows exact verification of LLM-written Clifford circuits against stabilizer targets ([arXiv 2609.33192](https://arxiv.org/abs/2609.33192)).

## Proof assistants (T3/T4)

| Tool | Prover | License / status | What it proves | Scale |
|---|---|---|---|---|
| SQIR + VOQC | Coq | [MIT](https://github.com/inQWIRE/SQIR/blob/main/LICENSE.md); extracted OCaml compiler [mlvoqc](https://github.com/inQWIRE/mlvoqc) | Verified optimizer and mapping passes; QPE, Grover, Shor ([README](https://github.com/inQWIRE/SQIR)) | Parametric in n (proof); VOQC runs on real QASM |
| VyZX | Coq 8.16–8.20 | Active, needs QuantumLib/SQIR ([GitHub](https://github.com/inQWIRE/VyZX)) | Soundness of ZX rules | Parametric |
| CoqQ | Coq 8.18 + MathComp | Pinned old dependencies, 23 commits ([GitHub](https://github.com/coq-quantum/CoqQ)) | Sound program logic for qwhile; QFT, HLF ([arXiv](https://arxiv.org/html/2207.11350)) | Parametric |
| qrhl-tool | Isabelle | Maintained; ITP 2026 paper ([LIPIcs](https://drops.dagstuhl.de/storage/00lipics/lipics-vol382-itp2026/html/LIPIcs.ITP.2026.2/LIPIcs.ITP.2026.2.html)) | Relational proofs for quantum crypto | N/A for circuits |
| Isabelle Marries Dirac | Isabelle AFP | [AFP](https://isa-afp.org/entries/Isabelle_Marries_Dirac.html) | Teleportation, Deutsch–Jozsa, no-cloning, QFT (dependent entry) | Small algorithms |
| Qbricks | Why3 | Paper ([arXiv 2003.05841](https://arxiv.org/html/2003.05841)) | Parametric circuit-building programs via higher-order path sums | Parametric |
| Physlib/QuantumInfo | Lean 4 | [Apache-2.0, ~1k stars](https://github.com/leanprover-community/physlib) | States, channels, entropies | Theory |
| QuantumLib (ex-Lean-QuantumInfo) | Lean 4 | [Apache-2.0, merged Dec 2026](https://github.com/Timeroot/Lean-QuantumInfo/blob/main/README.md) | Core library plus Lean-QEC, Lean-QIT, Lean-Quantum, and the Clifford project (work in progress) | Theory and QEC |
| Lean-QEC | Lean 4 | Inside QuantumLib | Stabilizer/CSS/BB codes; Lean-checked distance certificates via verified SAT reduction, e.g. [[90,8,10]] BB ([arXiv 2605.16523](https://arxiv.org/abs/2605.16523)) | Up to 144 qubits outside the kernel |

**Mathlib coverage.** Mathlib provides `Matrix.unitaryGroup` and `Matrix.kronecker_mem_unitary` (the Kronecker product of unitaries is unitary) ([Mathlib docs](https://leanprover-community.github.io/mathlib4_docs/Mathlib/LinearAlgebra/UnitaryGroup.html)), plus `Matrix.kroneckerMap` ([Kronecker](https://leanprover-community.github.io/mathlib4_docs/Mathlib/LinearAlgebra/Matrix/Kronecker.html)). Lean-Quantum adds tensor products, partial traces, Choi/Kraus/Stinespring and Haar measures on unitary groups, all compatible with Mathlib ([arXiv 2607.05492](https://arxiv.org/abs/2607.05492)). Lean-QIT adds codes and channel capacities ([arXiv 2607.09632](https://arxiv.org/abs/2607.09632)). I found no maintained Lean 4 equivalent of SQIR, meaning a gate-list circuit IR with a denotation and verified passes. qtm_synth would have to build that layer, and it is the natural T4 contribution.

## AI provers for circuit-identity lemmas

- **Aristotle (Harmonic):** API public since Oct 2025, sold commercially for C/Verilog/Rust since Oct 2026 ([preipodata](https://preipodata.com/research/harmonic/)). Its proofs are checked by the Lean kernel, and it returns proved, refuted with a counterexample, or unresolved ([Harmonic](https://aristotle.harmonic.fun/)). It is proprietary.
- **AlphaProof Code (DeepMind, 10 Nov 2026):** produced more than 6 million lines of Lean proving properties of Signal's code. Humans wrote and reviewed the specifications ([DeepMind](https://deepmind.google/blog/introducing-alphaproof-code/)).
- **Open options:**
  - [LeanCopilot](https://github.com/lean-dojo/LeanCopilot) (MIT): tactic suggestion and bring-your-own-model.
  - [DeepSeek-Prover-V2](https://github.com/deepseek-ai/DeepSeek-Prover-V2): open weights, model license; 88.9% on MiniF2F ([arXiv](https://arxiv.org/pdf/2504.21801)).
  - [Goedel-Prover-V2](https://arxiv.org/html/2508.03613).
  - [Kimina-Prover](https://huggingface.co/blog/project-numina/kimina-prover).
  - Eureka: a public Lean proof service running DeepSeek-V4.1-Flash ([arXiv 2611.41292](https://arxiv.org/html/2611.41292)).

All of these are benchmarked on competition mathematics. I found no published benchmark for quantum circuit identities. Expect lemmas like "this 3-qubit block equals Toffoli" to be routine with `decide`/`norm_num` over exact cyclotomic entries. Lemmas parametric in n will need human-written specifications.

## Verified Shor: prior art and reuse

The Coq SQIR/RCIR Shor implementation is certified end to end. It covers success probability and gate-count bounds, and it extracts to OpenQASM 2.0. However, it assumes fault-tolerant logical qubits and textbook in-place modular multiplication ([PNAS/PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10214188/)). It can be reused as a reference circuit generator and oracle: run it, extract QASM, then QCEC-check qtm_synth's Shor against it on small N. It cannot be reused as a Lean proof without a port. It also says nothing about QEC or the physical layers.

## Recommended verification ladder

- **T0 (week 1):** Schema, type, qubit-count, gate-set and resource-budget checks on every LLM output. Parse with Qiskit/OpenQASM 3 and reject before simulation.
- **T1 (month 1):** Simulation oracles on small instances: statevector ≤ ~25 qubits, plus Clifford/stabilizer checks for QEC blocks. Add QuCheck properties and statistical assertions for measured outputs. Run Muskit offline to score the test suite.
- **T2 (months 1–3, mandatory):** QCEC `verify_compilation()` after every lowering pass. Use PyZX/QuiZX as a second opinion. Store a certificate (engine, result, hash) next to each artifact. Any "not equivalent" or timeout result blocks release.
- **T3 (months 3–6):** Symbolic and parametric checks. Use QCEC with symbolic parameters, AutoQ Hoare triples for oracles, and feynver path sums where `.qc` export is cheap. Use Lean-QEC distance certificates for any code the QEC layer picks.
- **T4 (6 months+, aspirational):** A Lean 4 certified block library. Write a small SQIR-like `Circuit` IR on Mathlib unitaries and prove a library of rewrite lemmas and standard blocks (QFT, adders, modular multiplication) with LeanCopilot or Aristotle. Then check that pipeline outputs match certified blocks via T2. Porting the verified Shor to Lean is a multi-person-year effort and should be deferred.

**Ranking:**
1. QCEC
2. PyZX/QuiZX
3. QuCheck-style properties
4. Lean-QEC certificates
5. AutoQ
6. Lean block library

**Defer:** CoqQ, Qbricks, Isabelle tools (wrong ecosystem for this project), SliQEC (redundant), and a VOQC dependency (OCaml toolchain; use it only as a cross-check).

## Top 3 risks

1. **Scaling limits:** Full-unitary equivalence checking is QMA-hard in general. QCEC will time out on large or deep fault-tolerant circuits, so T2 must check pass by pass, not end to end.
2. **Specification gap:** Equivalence checking only proves the output matches the previous level. Nothing checks that the first circuit matches the English request. This needs human-reviewed specifications or reference oracles, as AlphaProof Code did.
3. **Lean churn:** QuantumLib and Physlib merged and restructured in Dec 2026, and the Clifford project is still in progress. A T4 library pinned to them may break often.

## Unverified / open questions

- AutoQ's license (a LICENSE file exists but I did not read it) and its current maintainer cadence.
- QCEC's practical qubit and gate limits for FT-scale circuits; there are no 2026 numbers.
- Whether VOQC/pyvoqc builds on current OCaml and Coq/Rocq releases.
- Whether a maintained Lean 4 circuit-IR library exists outside QuantumLib.
- Aristotle's pricing and data terms for an open-source project.
