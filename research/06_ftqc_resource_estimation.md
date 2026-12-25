# QEC engineering: a reproducible quantum-memory workbench

Start with a question a user can independently check: “How often does this stored logical bit flip under the specified noise?” Ship one auditable surface-code memory experiment before exposing a menu of decoders. This survey covers memory and error-correction experiments only, not algorithm synthesis or resource estimates.

## Compatibility and maintenance snapshot

As of 24 December 2026, version links point to registry metadata; dates are UTC upload dates for the first listed file of the registry’s selected version. **Recent** means a 2026 upload, **older** means a prior upload, not necessarily abandonment. For source-only entries, “push” is repository activity, not a release; n.a. means unverified. A means Apache-2.0. These are documented interfaces, not results of local interoperability tests.

| Component | License, release and maintenance evidence | Documented input → output |
|---|---|---|
| Stim | [A, 1.16.0, 2026-05-22, recent](https://pypi.org/pypi/stim/json) | [Stabilizer circuit → samples or detector error model (DEM)](https://github.com/quantumlib/Stim) |
| Sinter | [A, 1.16.0, 2026-05-22, recent](https://pypi.org/pypi/sinter/json) | [Circuits and decoder → resumable CSV with shots, errors, discards and metadata](https://github.com/quantumlib/Stim/tree/main/glue/sample) |
| Crumble | [Stim component, parent A, 2026-12-07 push](https://api.github.com/repos/quantumlib/Stim) | [Stim circuit → interactive HTML editor](https://github.com/quantumlib/Stim/tree/main/glue/crumble) |
| PyMatching | [A, 2.4.0, 2026-05-22, recent](https://pypi.org/pypi/pymatching/json) | [Matching graph or DEM and detection events → predicted corrections or observable flips](https://github.com/oscarhiggott/pymatching) |
| Riverlane Deltakit | [A, 0.10.2, 2026-10-12, recent](https://pypi.org/pypi/deltakit/json) | [Python QEC experiments → circuits, Stim conversion, decoding analysis](https://github.com/Deltakit/deltakit) |
| TQEC | [A, 0.2.0, 2026-03-25, recent](https://pypi.org/pypi/tqec/json); [December push](https://api.github.com/repos/tqec/tqec) | [DAE block graph, distance and noise → Stim circuit](https://github.com/tqec/tqec) |
| LaSsynth | [Stim tree, parent A; standalone release n.a.](https://api.github.com/repos/quantumlib/Stim) | [Port stabilizers and volume constraints → lattice-surgery realization, glTF visualization](https://raw.githubusercontent.com/quantumlib/Stim/main/glue/lattice_surgery/README.md) |
| liblsqecc | [GPL-3.0, 2026-09-23 push; release n.a.](https://api.github.com/repos/latticesurgery-com/liblsqecc) | [Logical instructions or QASM plus layout → JSON assembly of slices](https://github.com/latticesurgery-com/liblsqecc) |
| Loom | [A](https://github.com/entropicalabs/el-loom), [0.4.0, 2025-12-23, older](https://pypi.org/pypi/el-loom/json) | [Blocks and operations → circuits and detectors, Stim conversion](https://github.com/entropicalabs/el-loom) |
| OpenSurgery | [License/release n.a.; 2022-02-14 push](https://api.github.com/repos/alexandrupaler/opensurgery) | [Circuit → surgery layout visualization; legacy reference](https://github.com/alexandrupaler/opensurgery) |
| qLDPC | [A, 0.5.1, 2026-12-18, recent](https://pypi.org/pypi/qldpc/json) | [Code definitions → checks, logical operators and memory experiments](https://github.com/qLDPCOrg/qldpc) |
| Bravyi et al. bicycle scripts | [A, 2024-06-26 push; release n.a.](https://api.github.com/repos/sbravyi/BivariateBicycleCodes) | [Code parameters → measurement circuits, decoding matrices and simulations](https://github.com/sbravyi/BivariateBicycleCodes) |
| ldpc BP+OSD | [MIT, 2.4.1, 2025-12-08, older](https://pypi.org/pypi/ldpc/json) | [Parity checks and syndrome → error estimate](https://github.com/quantumgizmos/ldpc) |
| Relay-BP | [A, 0.3.0, 2026-11-27, recent](https://pypi.org/pypi/relay-bp/json) | [Batched syndromes → observable predictions](https://github.com/trmue/relay) |
| Tesseract | [A, 0.1.1.dev20261214041958, 2026-12-14, development build](https://pypi.org/pypi/tesseract-decoder/json) | [Syndrome → flipped observables or error hypotheses; Sinter support](https://github.com/quantumlib/tesseract-decoder) |
| Chromobius | [A, 1.1.1, 2025-11-21, older](https://pypi.org/pypi/chromobius/json) | [Color-code DEM and detection events → observable predictions](https://github.com/quantumlib/chromobius) |
| fusion-blossom | [MIT, 0.2.13, 2025-02-03, older](https://pypi.org/pypi/fusion-blossom/json) | [Weighted graph and defects → minimum-weight matching](https://github.com/yuewuo/fusion-blossom) |
| qecsim | [BSD-3-Clause, 1.0b9, 2021-02-10, older beta](https://pypi.org/pypi/qecsim/json) | [Code, noise model and decoder → simulation statistics](https://github.com/qecsim/qecsim) |
| Qiskit QEC | [A](https://api.github.com/repos/qiskit-community/qiskit-qec); [archived 2026-09-15](https://github.com/qiskit-community/qiskit-qec) | [Read-only framework; supported interchange n.a.](https://github.com/qiskit-community/qiskit-qec) |

## Research boundaries and open questions

- **Distillation versus cultivation:** Keep protocol studies separate from ordinary memory runs. Litinski’s [distillation scripts and notebook](https://github.com/litinski/magicstates) are analytical references [A, 2024-03-24 push](https://api.github.com/repos/litinski/magicstates); Gidney’s [cultivation artifact](https://github.com/Strilanc/magic-state-cultivation) generates experimental circuits, statistics and optional HTML views [A, 2024-09-26 push](https://api.github.com/repos/Strilanc/magic-state-cultivation). Standalone release dates n.a. Do not equate a postselected error fraction with an unconditional memory failure rate.
- **Gross-code validation:** Start with the 144-qubit [bivariate bicycle example](https://qldpc.readthedocs.io/examples/bivariate_bicycle_codes.html) and compare check conventions with [Bravyi’s implementation](https://github.com/sbravyi/BivariateBicycleCodes). Treat this as a memory benchmark, not evidence of a complete logical-operation compiler.
- **AlphaQubit:** The [authors’ paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11602728/) describes a learned syndrome decoder and points to pseudocode. Official redistributable weights, code license, package version and maintenance remain unverified. Exclude from mandatory dependencies.

## Ranked adoption plan

1. **V1: Stim, Sinter, PyMatching, optional Crumble.** Save the circuit, original and transformed DEMs, decoder configuration, dependency versions, noise parameters, basis, rounds, shot counts and discarded trials. Test both memory bases with zero noise and known injected faults. Report failure probability per experiment with uncertainty; do not silently convert to per-round rates.
2. **Next: TQEC and qLDPC as independent adapters.** Validate one small surgery block and one bicycle memory independently. Compare Relay-BP and BP+OSD on identical stored syndromes. Evaluate Deltakit as an alternative experiment frontend rather than requiring two orchestration layers.
3. **Later: specialized research plugins.** Evaluate Loom and LaSsynth for layout inspection, Chromobius for color codes, and Tesseract and fusion-blossom for decoder comparisons. Keep historical artifacts outside production dependencies.

## Three release risks

- **Noise mismatch:** [Stim circuit noise is restricted to Pauli channels](https://github.com/quantumlib/Stim). Reject unsupported inputs instead of silently substituting noise.
- **Decoder mismatch:** [Ordinary matching assumes independent graphlike mechanisms](https://github.com/oscarhiggott/pymatching). Record any decomposition and flag changed correlations.
- **Dependency drift:** [Tesseract’s development build](https://pypi.org/pypi/tesseract-decoder/json) and [Qiskit QEC’s archive](https://github.com/qiskit-community/qiskit-qec) illustrate distinct risks. Pin tested versions and require fixture replay before upgrades.
