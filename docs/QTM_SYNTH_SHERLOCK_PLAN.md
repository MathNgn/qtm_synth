# qtm_synth: Sherlock Mode plan and 10-loop build breakdown

Date: 24 December 2026, revised 25 December 2026. Status: plan v2, before any production code. Name: `qtm_synth`. Home: `mathngn.org/qtm_synth`.

What changed in v2: the founding decisions; a survey of seven hardware types; a survey of language-model-driven hardware design; a third test build that goes from a device specification to a chip layout and back; a publishing and teaching track attached to every loop; the physical layer pulled forward so that hardware design is visible from Loop 1.

Goal, in one sentence: type "I would like a circuit to do Shor's algorithm" and get back a design that has been synthesized, checked, simulated where possible, costed where not, and lowered toward a specific machine, the way a hardware synthesis tool turns a high-level description into hardware.

## Summary

- Build a thin, vendor-neutral, Apache-2.0 orchestration layer. Do not write a new compiler, simulator or language model. The value is in the join: English to a typed design intent, to pre-verified blocks, to multi-level lowering, with an independent check stored at every step.
- Compiler spine: Qiskit SDK 2.6.x. On-disk source of truth: OpenQASM 3.1 text plus a JSON design sidecar. Verifier: MQT QCEC with PyZX as second opinion. Simulators: Aer and Stim. Block library: Qualtran with a Qrisp adapter. Resource estimator: Microsoft `qdk.qre`. Physical layer: GDSFactory QPDK, SQuADDS, Palace, scqubits.
- The language model is swappable. It writes the intent and composes blocks. It never has the last word on correctness.
- Two small test builds of this pipeline ran here. GHZ, Grover and Shor for N = 15 went end to end with every lowering certified, and Shor for N = 21 factored correctly on the simulator. They also exposed two limits that shape the design: the checker can return no verdict in its default settings, and whole-circuit checking already fails at N = 21.
- Hardware, after a fresh survey: superconducting first for true chip-level design, neutral atoms second because that is where an outsider can run a custom geometry on a real machine today, photonics as a later option that reuses the same layout tooling.
- A third test build ran the physical direction end to end: a device specification (5.0 GHz transmon, 7.0 GHz readout resonator) became a chip layout file, then an extracted Hamiltonian, then a pass or fail against the specification. The design that meets every target passed but was not certified, because its capacitances were extrapolated outside the range the field solver had covered. That is the physical-layer twin of the checker lesson above.
- In every published system with credible numbers, the language model proposes and a deterministic solver or checker disposes. No open tool yet carries a certificate from specification to Hamiltonian to layout to solver-verified parameters, and there is no public benchmark for physical quantum design. Both are openings for this project.
- Every loop ships four things besides code: a blog post, a tutorial notebook that runs on a laptop, a talk, and a paper where one is earned.
- Ten loops follow. Loops 1 to 5 give a public v0.1 that answers the Shor request honestly at two scales: a checked, simulated circuit for small N and a resource report for RSA-2048. Loops 6 to 10 go down the stack to error correction, devices, pulses, chip layout and machine-checked blocks.

## Decisions, 25 December 2026

1. Home: mathngn.org, the hub for MathNgn's open-source knowledge work. The project lives at `mathngn.org/qtm_synth`.
2. Name: `qtm_synth`.
3. First physical modality: superconducting, provided a fresh survey of what exists today supports it. The survey (`research/10_modality_survey.md`) supports it for chip-level design, with one qualification: nobody outside a funded programme can cheaply get a superconducting chip made. Neutral atoms are therefore added as the second target and the first one with a path to real hardware.
4. Vision: headway in LLM-based design and implementation of quantum hardware, abstract or physical, and a breath of fresh air for learners, educators and practitioners. Every loop ships a blog post, a tutorial, a seminar and, where earned, a paper alongside the code.

Still assumed: a team of one to three people, Python first with Lean 4 in-house, Apache-2.0 license.

## Step 1. Reflect: seven places this project can fail

| # | Candidate | Why it matters |
|---|---|---|
| 1 | The specification gap | English is ambiguous. "Shor's algorithm" does not say which N, which arithmetic, which machine, or which level of the stack. |
| 2 | Silent semantic errors from the language model | Logic errors are the dominant failure in generated quantum code, 43% of failures on one suite ([arXiv 2605.27210](https://arxiv.org/html/2605.27210v1)), and retrieval made silent semantic defects worse, not better ([ICECCS 2026](https://lexuanbach.github.io/publication/ICECCS2026.pdf)). |
| 3 | No single spine covers every level | Qiskit 2.0 removed pulse support ([Qiskit 2.0 migration guide](https://quantum.cloud.ibm.com/docs/en/guides/qiskit-2.0)), and OpenQASM 3 has no native notion of logical qubits, syndromes or magic states. |
| 4 | Scale | A 2048-bit Shor circuit cannot be flattened or simulated. A state vector tops out near 30 qubits on a 32 GiB laptop at 16 bytes per amplitude ([Aer documentation](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html)). |
| 5 | Verification does not scale, and can fail quietly | Exact equivalence checking is exponential in general. The test build here also showed the checker returning "no information" intermittently. |
| 6 | Upstream churn, licenses, small team | Aer is in reduced maintenance ([Aer README](https://github.com/Qiskit/qiskit-aer)); Qualtran is pre-1.0; several useful tools are GPL or EPL. |
| 7 | Commoditization | Frontier agents plus vendor tool servers can already do basic English-to-circuit. Intel has agreed to acquire Classiq ([Intel newsroom](https://www.intel.com/content/www/us/en/newsroom/news/corporate/intel-classiq-accelerate-scalable-quantum-computing.html)). |

## Step 2. Distill: the three that decide the architecture

| Rank | Root issue | Design answer | How we test it |
|---|---|---|---|
| 1 | Correctness of language-model output (candidates 1, 2, 5) | Typed DesignIntent, retrieval of pre-verified blocks, deterministic verify and repair loop. Anything not positively certified is a failure. | Internal "spec to verified circuit" suite scored by equivalence checking, never by a model's opinion. |
| 2 | One representation cannot span six levels (candidates 3, 4) | OpenQASM 3.1 plus JSON sidecar as source of truth, hierarchical blocks kept unflattened, a separate artifact type per level with back-annotation. | Round-trip tests per level; RSA-2048 must produce a resource report without ever building a flat circuit. |
| 3 | Why this project should exist (candidates 6, 7) | "Verified open quantum EDA": neutral, permissive, a certificate at every step, every engine behind a thin replaceable adapter. | Beat a plain frontier-model baseline on verified-correct rate and on gate counts for the same prompts. |

## Step 3. Investigate: what the evidence says, layer by layer

Full notes with complete source lists are in `research/01` through `research/09`. The table gives the decision for each layer.

| Layer | Adopt first | Add later | Avoid or isolate |
|---|---|---|---|
| Compiler spine | Qiskit SDK 2.6.3, Apache-2.0, Rust core; 2.6 adds a C pass manager that can lower through several typed IRs ([IBM Qiskit 2.6 summary](https://www.ibm.com/quantum/blog/qiskit-2-6-release-summary/md)) | Guppy and HUGR ([hugr repository](https://github.com/quantinuum/hugr)), CUDA-Q Logical ([NVIDIA press release](https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Expands-Open-Source-CUDA-Q-Platform-for-Fault-Tolerant-Quantum-Computing/)), PennyLane 2.0 once out of beta ([PennyLane blog](https://www.pennylane.ai/blog/2026/12/pennylane2-release-2.0.0b1)) | A home-grown MLIR dialect for now; revisit after the MVP and prefer [jeff](https://github.com/unitaryfoundation/jeff) or the ORNL FTQC dialect ([arXiv 2611.13301](https://arxiv.org/html/2611.13301)) |
| On-disk format | OpenQASM 3.1 ([spec release](https://github.com/openqasm/openqasm/releases/tag/spec/v3.1.0)) plus JSON sidecar | QIR as a generated artifact ([Microsoft QIR profiles](https://learn.microsoft.com/en-us/azure/quantum/quantum-computing-target-profiles)) | Treating QIR or any vendor format as the source of truth |
| Synthesis | Qiskit HighLevelSynthesis plugin bus ([plugin docs](https://quantum.cloud.ibm.com/docs/en/api/qiskit/transpiler_synthesis_plugins)), [PyZX](https://github.com/zxcalc/pyzx), [trasyn](https://github.com/HaoTy/trasyn), [MQT SyReC](https://github.com/munich-quantum-toolkit/syrec) for oracles | [GUOQ](https://github.com/qqq-wisc/guoq) and [Synthetiq](https://github.com/eth-sri/synthetiq) as a slow optional mode | [BQSKit](https://github.com/BQSKit/bqskit/releases) (no release since v1.2.1), Quartz, AlphaTensor-Quantum |
| Algorithm blocks | [Qualtran](https://github.com/quantumlib/qualtran) bloqs for hierarchy and symbolic costs; [Qrisp](https://github.com/eclipse-qrisp/Qrisp) adapter for executable Shor and arithmetic | Coq SQIR verified Shor as a reference generator ([PNAS](https://pmc.ncbi.nlm.nih.gov/articles/PMC10214188/)) | Linking Qrisp into core: it is EPL-2.0 or GPL-2.0 with Classpath exception, and its current release does not support Python 3.14 ([Qrisp on PyPI](https://pypi.org/project/qrisp/)) |
| Simulation | Aer 0.18.4 on CPU; [Stim](https://github.com/quantumlib/Stim), Sinter and PyMatching for error correction | QuTiP for pulse dynamics ([QuTiP guide](https://qutip.readthedocs.io/en/stable/guide/dynamics/dynamics-master.html)), [quimb](https://quimb.readthedocs.io/en/latest/tensor-circuit.html), CUDA-Q | Depending on Aer's interface: keep ours independent, with Qulacs as a fallback; Qiskit Dynamics is archived ([repository](https://github.com/Qiskit/qiskit-dynamics)) |
| Verification | [MQT QCEC](https://pypi.org/project/mqt-qcec/) 3.12.1 after every pass; PyZX second opinion | [AutoQ](https://github.com/fmlab-iis/AutoQ) Hoare triples; Lean-QEC distance certificates ([arXiv 2605.16523](https://arxiv.org/abs/2605.16523)); Lean 4 block library | [Muskit](https://github.com/Simula-COMPLEX/muskit) inside the codebase (AGPL; run it as an external CI tool) |
| Resource estimation | Microsoft `qdk.qre` ([QREv3 wiki](https://github.com/microsoft/qdk/wiki/QREv3)), MIT | Qualtran cost models as cross-check; QREF schema for logical counts | [BenchQ](https://github.com/zapatacomputing/benchq) (dormant) |
| Error correction | Stim, Sinter, PyMatching | [TQEC](https://github.com/tqec/tqec), [qLDPC](https://github.com/qLDPCOrg/qldpc) | GPL lattice-surgery compilers in core |
| Device and physical | [QDMI](https://munich-quantum-software-stack.github.io/QDMI/v1.4.1/) device snapshots bridged to a Qiskit Target; [GDSFactory QPDK](https://gdsfactory.github.io/quantum-rf-pdk/); [SQuADDS](https://pypi.org/project/SQuADDS/); [AWS Palace](https://github.com/awslabs/palace); [scqubits](https://pypi.org/project/scqubits/) | [Quantum Metal](https://pypi.org/project/quantum-metal/) bridge; [QuDeS](https://github.com/LFL-Lab/QuDeS) as a pattern reference | [KQCircuits](https://github.com/iqm-finland/KQCircuits) in core (GPL-3.0); spin, ion and photonic CAD for now |
| Language model | Model-agnostic, structured output, tool contract via MCP and Agent Skills; reuse the [Qiskit MCP servers](https://raw.githubusercontent.com/Qiskit/mcp-servers/main/README.md) and [Qiskit skills](https://raw.githubusercontent.com/Qiskit/skills/main/README.md) | A small local model trained on logged verifier traces | Fine-tuning now; an LLM acting as the verifier |

Three findings carry most of the weight.

1. The best hosted models are statistically tied on quantum code. In ORNL's audit of 15 models on 530 tasks, the top scores on the hard Qiskit suite were 63.8, 58.1 and 56.0, and no gap between the top two survived correction on any suite ([arXiv 2610.28678](https://arxiv.org/html/2610.28678)). Model choice is not the lever; verification is. IBM itself shut down its hosted specialised assistant on 29 May 2026 ([IBM changelog](https://qiskit.github.io/documentation/main/docs/guides/changelog-quantum-compute-service)).
2. The closest prior art leaves the gap we want. OrcheQ goes from natural language to simulated circuits with eight agents, but its verifier is itself a language model with F1 of 0.70 ([arXiv 2612.35827](https://arxiv.org/abs/2612.35827)). Google's agentic compilation work shows the stronger pattern, generated circuits accepted only by classical checks ([arXiv 2610.23832](https://arxiv.org/pdf/2610.23832)), and evaluator-guided model search has already beaten prior Toffoli and qubit counts on seven of eight tasks ([arXiv 2610.22367](https://arxiv.org/abs/2610.22367)).
3. The market position is open. Classiq's engine is closed and is being absorbed into Intel's spin-qubit stack ([Intel newsroom](https://www.intel.com/content/www/us/en/newsroom/news/corporate/intel-classiq-accelerate-scalable-quantum-computing.html)). The open tools are strong pieces without a neutral join from English down to layout.

### What the test build showed

A 144-line pipeline was built and run in this workspace (`spikes/ghz_grover/`), on Python 3.14.8 with Qiskit 2.6.3, Aer 0.18.4 and QCEC 3.12.1. I re-ran it myself rather than relying on the first report.

| Design | Target, opt level | CX count | Depth | QCEC verdict | Top simulated outcome (4096 shots) |
|---|---|---|---|---|---|
| GHZ, 3 qubits | line and heavy-hex fragment, 0 and 3 | 5 to 8 | 8 | equivalent up to global phase | 000: 2069, 111: 2027 |
| Grover, marked 101 | line, 0 | 54 | 150 | equivalent up to global phase | 101: 3891 |
| Grover, marked 101 | line, 3 | 38 | 110 | equivalent up to global phase | 101: 3891 |
| Grover, marked 101 | heavy-hex fragment, 0 | 54 | 150 | equivalent up to global phase | 101: 3900 |
| Grover, marked 101 | heavy-hex fragment, 3 | 40 | 106 | equivalent | 101: 3900 |

Evidence: `spikes/ghz_grover/results/*.json`, `spikes/ghz_grover/spike.py:77-88` (verify), `spike.py:113-135` (pipeline).

Findings that change the plan:

- The verify step is flaky in its default configuration. The first report said "5 passed". On repeat, 10 of 30 runs of the test suite failed, then 15 of 25, always with `RuntimeError: no_information` on the Grover case. I isolated it: with QCEC's default parallel checkers, the Grover circuit on the line target at optimization level 3 returned `no_information` in 11 of 30 fresh test processes. With `parallel=False`, or with the ZX checker switched off, it returned a positive verdict in 30 of 30. The same default call did not fail in 160 standalone script runs, so the trigger depends on the process environment and I have not found the root cause. Reproducer: `spikes/ghz_grover/test_qcec_flake.py`. Sample sizes are small; treat the rates as indicative.
- Consequence: the gate must be deterministic (sequential checkers, pinned configuration), must treat `no_information` and timeouts as "not certified", and must never fall through to a pass. This is the "silent fallback masking errors" pattern from the Sherlock checklist.
- Optional engines conflict. `mqt.ddsim` 2.7.0 pins an older `mqt-core` than QCEC 3.12.1 needs (`spikes/ghz_grover/install-results.txt`), and the current Qrisp release does not support Python 3.14. Engines therefore run as separate worker processes in their own environments, which also solves the license isolation.
- The hard part was not the gates. It was keeping the meaning of the outputs straight through layout, routing permutations and bit order.
- Equivalence checking proves each level matches the one above. It cannot tell you the first circuit matches the English.

### What the Shor demo showed

A second build (`spikes/shor/`, 269 lines) takes the intent `{"algorithm": "shor", "N": 15, "a": 7}` through the same pipeline: build, lower, check, simulate, emit. Full notes are in `research/09b_shor_demo.md`. I re-ran its test suite eight times (20 passed each time), re-checked one lowering with QCEC, and recomputed the factoring success rate with my own post-processing.

| Case | Qubits | Two-qubit gates, logical | Two-qubit gates after lowering (opt 3) | QCEC | Simulated result |
|---|---|---|---|---|---|
| N = 15, all 7 valid bases, hand-built multipliers | 12 | 32 to 36 | 96 to 237 on a line, 104 to 238 on heavy-hex | 28 of 28 certified, 0.06 to 1.05 s each | Factors 3 and 5 recovered with probability about 0.49 to 0.52 per shot for six bases; base 14 correctly never factors |
| N = 15 with depolarizing noise (0.1% one-qubit, 1% two-qubit) | 12 | same | same | same | Success probability drops to about 0.29 to 0.33 |
| N = 21, base 2, Qrisp modular arithmetic | 24 | 12,631 | 36,512 on a line | Not certified: no verdict within the time limit | Factors 3 and 7 recovered with probability 0.317 (theory 1/3) |
| N = 21, base 2, dense permutation fallback | 15 | 10,090 | 16,527 on a line | Not certified: `no_information` at 120 s | Factors 3 and 7 recovered with probability 0.328 |

Evidence: `spikes/shor/out/summary.json`, `spikes/shor/out/metrics_N21_a2_permutation.json`, `spikes/shor/shor_spike/shor.py:144-156` (verify), `spikes/shor/tests/test_shor.py`. My independent recomputation gave 0.494 for N = 15 with base 7 and 0.331 for N = 21 on the permutation build. The N = 21 Qrisp row is from the original run recorded in `research/09b_shor_demo.md`; I did not repeat that 15-minute run.

Findings that change the plan:

- Whole-circuit equivalence checking stopped working between 12 qubits with a few hundred gates and 15 to 24 qubits with ten thousand or more. That is one step above the toy case. Certification beyond it has to be compositional: check each block against its oracle (a modular multiplier is a permutation and can be tested exhaustively on basis states at small width), check each pass on the block it touched, and add a statistical check of the measured success rate against theory.
- The same checker flake appeared independently here, once, with default settings, and went away with the sequential configuration.
- Qiskit no longer ships Shor, and its circuit library has adders and multipliers modulo a power of two only, so general modular arithmetic has to come from Qrisp or Qualtran. Qrisp was the only executable source that worked. Its current release, 0.9.10, declares Python below 3.14 ([Qrisp on PyPI](https://pypi.org/project/qrisp/)), so on Python 3.14 the installer silently fell back to 0.8.2. A separate worker environment on Python 3.13 fixes this.
- T counts for the same circuit ranged from 105 (arithmetic only, exact) to about 8,000 (with rotations approximated at a precision that was not controlled). Every T count the tool reports must carry the synthesis method and precision.
- The textbook Beauregard layout needs 2n+3 qubits, which is 11 for N = 15 and 13 for N = 21 ([Beauregard, quant-ph/0205095](https://arxiv.org/html/quant-ph/0205095)). Reaching it requires an iterative phase-estimation block with mid-circuit measurement, which belongs in Loop 3.


### What the hardware survey showed

Seven hardware types were scored on six criteria, 5 points each (`research/10_modality_survey.md`). The scores are the survey's judgement, not a measurement.

| Hardware type | Score / 30 | Open design chain | Can an outsider reach real hardware? |
|---|---|---|---|
| Neutral atoms | 27 | Atom positions plus laser pulses, simulated in [Bloqade](https://pypi.org/project/bloqade/0.39.0/), [Pulser](https://pypi.org/project/pulser/) and [AtomTwin.jl](https://github.com/aQCess/AtomTwin.jl) | Yes. QuEra Aquila, up to 256 qubits, analog mode, user-defined geometries, on [Amazon Braket](https://aws.amazon.com/braket/quantum-computers/quera/) |
| Superconducting transmon | 26 | The only complete permissive chain from layout to field solver to Hamiltonian: [QPDK](https://gdsfactory.github.io/quantum-rf-pdk/), [SQuADDS](https://pypi.org/project/SQuADDS/), [Palace](https://github.com/awslabs/palace), [scqubits](https://pypi.org/project/scqubits/), with measured devices in [SQuADDS_DB](https://huggingface.co/datasets/SQuADDS/SQuADDS_DB) | Not cheaply. [MIT Lincoln Laboratory SQUILL](https://www.ll.mit.edu/r-d/projects/squill-foundry) serves the U.S. research community on government-funded programmes; [QuantWare](https://quantware.com/product/foundry-services) is by quotation |
| Photonic | 25 | Shares gdsfactory with the superconducting flow | Partly. The [SiEPIC openEBL](https://github.com/SiEPIC/openEBL-2026-10) runs fabricate passive silicon designs for current and former students of SiEPIC courses |
| Trapped ions | 16 | Trap field solvers are commercial | Cloud gate access only |
| NV centres | 15 | Spin simulators are open; cavity design is not | Bench-top sensing only |
| Spin qubits | 12 | Device simulation depends on proprietary [QTCAD](https://docs.nanoacademic.com/qtcad/installation/qtcad/) | No |
| Topological | 8 | None | No |

Decision that follows:

1. Superconducting first. It is the only type where "design the chip" means the same thing it means in classical EDA, and where every step runs on a laptop with permissive licences.
2. Neutral atoms second. The design artifact is a list of atom coordinates and a pulse schedule, and it can be executed on a real machine. Note that Aquila is analog only, so the first real-hardware demo is an analog blockade experiment, not a gate circuit. Gate-level neutral-atom designs stay in simulation until a gate-mode machine with open access exists.
3. Photonics third, when someone needs it. The openEBL eligibility rule (course alumni) has to be met first.

Consequence for the architecture: the physical level needs two kinds of artifact. A static mask (superconducting, photonic) is geometry fixed at fabrication. A programmable geometry (neutral atoms) is coordinates and pulses chosen per run. One schema with a forced fit would serve neither.

### What language models do in hardware design today

Full notes are in `research/11_llm_hardware_design.md`. I checked three of its sources against the original pages; the rest are as the note reports them.

- Abstract level, working today: an IBM team used a language model inside an evolutionary search and found 465 candidate error-correcting codes ([IBM Research](https://research.ibm.com/blog/ai-for-qec)). Other groups report fault-tolerant circuit synthesis gated by an exhaustive verifier ([arXiv 2611.18504](https://arxiv.org/html/2611.18504)), magic-state factory search ([arXiv 2610.06535](https://arxiv.org/pdf/2610.06535)) and verifiable compilation ([arXiv 2610.23832](https://arxiv.org/html/2610.23832)).
- Physical level, working today: the accuracy comes from a fast physics model, and the language model only orchestrates. QCap predicts the capacitance matrix of a 9-qubit layout in 12 seconds on a laptop, against 19.9 hours in Ansys. On 4,009 held-out test designs its median error against the Ansys result is 0.177%. Its models and data are open ([QCap, arXiv 2611.22057](https://arxiv.org/abs/2611.22057)). An inverse transmon design method reports 0.73% frequency error ([arXiv 2607.20795](https://arxiv.org/abs/2607.20795v2)).
- Where models are still weak: on RealQ-Bench, 20 laboratory workflows with executable verifiers, the mean score over 14 model and harness configurations is 0.31, and the best configuration averages 0.24 on the tasks that infer physical parameters from data ([RealQ-Bench, arXiv 2612.34082](https://arxiv.org/abs/2612.34082)).
- Commercial prompt-to-layout exists, and its own documentation says the output is not fabrication-ready ([Silicofeller MCP tools](https://silicofeller.com/docs/integrations/mcp-tools.html)).

The pattern is the same at every level: a model that proposes, a deterministic evaluator that decides. The gap this project can own is the open chain from specification to Hamiltonian to layout to solver-verified parameters, with a certificate at each hop, and a public benchmark for it. Working name for the benchmark: QDesignBench.

### What the physical-layer test build showed

A third test build ran the hardware direction on this machine, CPU only (`spikes/phys/`, notes in `research/13_physical_spike.md`). I re-ran its tests (7 passed) and recomputed the first row below with my own charge-basis diagonalisation, which does not use scqubits.

Specification: transmon at 5.0 GHz with anharmonicity −250 MHz, readout resonator at 7.0 GHz, coupling g = 80 MHz.

| Step | Result | Where the number comes from |
|---|---|---|
| Specification to junction and capacitance | EJ 15.348 GHz, EC 0.2231 GHz, total capacitance 86.82 fF, junction inductance 10.65 nH | scqubits solve; reproduced independently to better than 1 kHz |
| Layout | 1411 × 1694 µm GDS cell: double-pad transmon, coupling plate, meandered quarter-wave resonator | QPDK on gdsfactory |
| Line parameters | Effective permittivity 6.2245 from a local 2-D finite-element solve, within 0.001% of the zero-thickness formula | gmsh plus scikit-fem, run here |
| Stock design, coupling plate 394 µm | Qubit, anharmonicity and resonator within tolerance; g = 180 MHz against 80. Fails | Capacitances from QPDK's precomputed Palace tables |
| Tuned design, coupling plate 55 µm | All four targets within tolerance (anharmonicity −241 MHz, g 80.0 MHz). Passes, not certified | Capacitances extrapolated; the tables cover 300 to 394 µm only |
| Negative controls | Resonator length × 0.9 and junction inductance × 1.2 are both rejected | Same check |
| Database cross-check | Closest SQuADDS record: 5.03 GHz, −253.6 MHz, g 76.8 MHz, but resonator at 6.66 GHz. Not a solution | SQuADDS lookup |

What this teaches:

- The chain is real and light. Everything installed with pip on Python 3.14 and each step ran in seconds. Palace itself now installs as a wheel ([palace-solver on PyPI](https://pypi.org/project/palace-solver/)), and its bundled example ran here in about 11 seconds. It has not yet been run on our own geometry.
- "Pass" and "certified" are different words at this level too. The only design that meets the specification sits outside the range any field solver has covered, so the tool correctly refused to certify it. Every physical number must carry its provenance: solved, solver table, extrapolated, formula, database.
- The check in this build is a round trip, not an independent verdict. I read the code: the designer and the checker call the same forward model, so agreement on frequency and coupling shows the inversion converged, not that the chip would behave that way. The independent evidence in the build is narrower: the reproduced transmon solve, the local finite-element line solve, and a circuit-model resonance that agrees with the Hamiltonian to 2.7 MHz on the stock design. At this level the rule has to be: the designer may use tables and surrogates; sign-off must be a solver run on the emitted layout, by a different path.
- Model choice moves the resonator by more than the tolerance. Metal thickness shifts it by about 90 MHz and a lumped model differs from a distributed one by about 97 MHz, against a ±20 MHz tolerance. The model has to be pinned and named in the certificate.
- Defaults bite. QPDK's default resonator termination gives no resonance near 7 GHz in the circuit model; the shorted variant had to be selected by hand. Pin versions and test the defaults.

## Step 4. Analysis: the architecture

### Six levels, one artifact each

| Level | What it describes | Artifact | Engines | Check that gates the level |
|---|---|---|---|---|
| L1 Intent | Algorithm, sizes, oracle, target, error budget | `intent.json` (typed schema) | Language model with structured output | Schema, types, user confirmation of defaults |
| L2 Logical | Hierarchical blocks, then logical circuit | Block tree plus OpenQASM 3.1 | Qualtran, Qrisp worker, Qiskit | Reference oracle per block; simulation on small instances |
| L3 Fault-tolerant | Code, distance, magic states, logical schedule | Sidecar section plus Stim circuits | `qdk.qre`, Stim, Sinter, PyMatching, later TQEC | Resource regression suite; logical error rate from sampling |
| L4 Native | Gate set, connectivity, layout | OpenQASM 3.1 on a device snapshot | Qiskit transpiler, HLS plugins, PyZX, trasyn | QCEC after every pass, PyZX second opinion |
| L5 Pulse | Calibrations and schedules | OpenQASM 3 `defcal` | QuTiP, Dynamiqs | Simulated gate fidelity against the L4 unitary |
| L6 Physical, static mask | Chip geometry and extracted Hamiltonian (superconducting; photonic later) | GDSII plus Hamiltonian JSON with provenance per number | GDSFactory QPDK, scqubits, Palace; QCap and SQuADDS as fast estimators | Solver run on the emitted layout, by a different path than the designer used; layout rule check |
| L6 Physical, programmable geometry | Atom coordinates and pulse schedule (neutral atoms) | Register plus pulse JSON | Bloqade, Pulser | Device bounds check; simulated dynamics; optional run on real hardware |

Results flow back up: gate times and errors extracted at L5 and L6 replace the assumed numbers in the L3 and L4 models. This back-annotation loop is what makes it a tool for designing computers, not only circuits.

Requests can enter at more than one level. "A circuit for Shor's algorithm" enters at L1 and goes down. "A 5 GHz transmon with a 7 GHz readout resonator" is a device intent that enters at L6 and is checked against its own specification. Both use the same pattern: typed intent, proposer, deterministic check, certificate.

### Control flow for one request

1. English goes to the language model, which must return a DesignIntent that validates against the schema, or a list of clarifying questions.
2. The intent is matched to parameterized blocks in the library. Each block carries a reference oracle.
3. The model composes blocks into the L2 artifact. It does not write free-form SDK code.
4. A scale router decides: simulate (small), sample with stabilizer methods (Clifford and error-correction work), or estimate only (large). It never substitutes an estimate for a simulation without saying so.
5. Each lowering pass is followed by a check. A failed or inconclusive check returns a counterexample to the model for a bounded number of repair attempts, then stops with an honest failure.
6. Every artifact is written with a certificate: engine, version, configuration, verdict, hash of inputs and outputs.

### Verification ladder

| Tier | What | When |
|---|---|---|
| T0 | Schema, type, width, gate-set and budget checks | Loop 1 |
| T1 | Simulation oracles, property tests ([QuCheck](https://arxiv.org/abs/2503.22641)), statistical assertions on samples | Loops 1 to 3 |
| T2 | QCEC after every pass, PyZX second opinion, stored certificates; mandatory | Loop 1 onward |
| T3 | Symbolic and Hoare-style checks for oracles; Lean-checked code distances | Loops 6 and later |
| T4 | Lean 4 certified block library | Loop 10 |

The ladder above is for circuits. The physical levels need their own oracles, and the same rule applies: no positive verdict, no certificate.

| What is being designed | Oracle |
|---|---|
| Error-correcting code or fault-tolerant gadget | Stim sampling, exhaustive fault enumeration at small size, Lean-checked distance |
| Logical error rate claim | Sinter sampling against the model used by the estimator |
| Device Hamiltonian | Extracted parameters within stated tolerance of the specification, each number tagged with provenance |
| Layout electromagnetics | Field-solver run on the emitted layout; agreement of two independent solvers or models for sign-off |
| Layout manufacturability | KLayout design-rule and connectivity checks |
| Pulse | Open-system simulation of gate fidelity against the L4 unitary |
| Calibration procedure | A simulated device with hidden true parameters that the procedure must recover |

No Lean 4 counterpart of the Coq SQIR circuit library turned up in this survey, which makes T4 a place where this project could own something new, and it fits existing in-house Lean work.

### Risk register

| Risk | Likelihood | Mitigation | Trip-wire |
|---|---|---|---|
| Checker gives no verdict or times out | Seen in both test builds | Deterministic configuration, block-by-block and pass-by-pass checks, second checker, "not certified" is a failure | Any uncertified artifact in a release build |
| First circuit does not match the English | High | Typed intent echoed back to the user, reference oracles, human-reviewed specs for library blocks | A golden design whose oracle disagrees with its block |
| Upstream break | High | One adapter per engine, pinned versions, worker processes, weekly canary CI against latest releases | Canary red for more than two weeks |
| License contamination | Medium | Apache-2.0 core; GPL, EPL and proprietary engines only as opt-in workers; CI license check | Any non-permissive dependency in the core wheel |
| Sidecar turns into an ad-hoc IR | Medium | Schema reviews each loop; adopt jeff or an MLIR dialect when error-correction structure no longer fits | More than one level needing custom parsing of sidecar blobs |
| Resource numbers mislead | Medium | Named hardware profiles on every number; regression suite against published estimates | Estimate outside tolerance on the regression suite |
| Physical "pass" on extrapolated or tabulated data | Seen in the third test build | Provenance tag on every number; certified only when a solver ran on the emitted layout inside its validated range | Any certified design with an extrapolated input |
| Designer and checker share a model | Seen in the third test build | Sign-off by a different path than the designer; two-solver agreement | A check that cannot fail when the shared model is wrong |
| No affordable fabrication for superconducting chips | Certain today | Validate against measured devices in SQuADDS_DB; neutral atoms as the real-hardware path; seek an academic partner | A user asks for a tape-out the project cannot route |
| Content ships ahead of code | Medium | Each post and notebook is tied to a tagged release and executed in CI | A published notebook that fails on the current release |
| Frontier agents make the front end a commodity | Medium | Compete on certified output and lower gate counts, not on chat | No measurable gain over a plain-model baseline by Loop 4 |

## Step 5. Suggestions: the ten loops

Each loop is build, verify, demo, with an exit test that either passes or does not. Durations are my estimates for one to three people, not measurements: roughly one to three weeks each for Loops 1 to 5, longer below that.

### Loop 1. Walking skeleton

- Build: public repository under the MathNgn organization from the first commit, Apache-2.0, CI, license check. DesignIntent schema v0. Five golden designs written by hand: GHZ, QFT, QPE, Grover, Shor for N = 15. Qiskit lowering to two targets. Deterministic QCEC gate. Aer run. OpenQASM 3 plus sidecar and certificate output. A command-line entry point.
- Exit test: all five designs produce certified artifacts on two targets; the suite passes 100 consecutive runs; a deliberately corrupted circuit is rejected every time. Start from the two test builds under `spikes/`.
- Diagnostics to add now: log every checker verdict with its configuration and wall time; count `no_information` and timeouts as their own metric.
- Physical hello world, same loop: one device intent, the transmon with readout resonator from the third test build, taken from specification to GDS to Hamiltonian to check, with a provenance tag on every number. Run Palace on the 55 µm coupling coupon so that the design that meets the specification is checked by a solver and not by extrapolation. Exit test: the design is certified by a path the designer did not use, or the tool reports honestly that it is not.
- Why public on day one: the Journal of Open Source Software requires a repository to have been public with active development for more than six months before submission, and requires disclosure of AI use ([JOSS submission rules](https://joss.readthedocs.io/en/latest/submitting.html)). The clock starts at the first public commit.

### Loop 2. English front end

- Build: model-agnostic adapter with structured output into DesignIntent. Clarifying questions when required fields are missing. Repair loop fed by checker counterexamples. An MCP server and a SKILL.md so that Cursor and other agents can drive the tool.
- Exit test: 50 English prompts over the golden designs. Report the verified-correct rate for at least two different models, and the rate for the same models writing raw SDK code without the pipeline. Record a baseline on the hard Qiskit benchmark.
- Guardrail: the echoed intent is shown to the user before synthesis, which is the only defence against the specification gap at this stage.
- Two intent families from the start: circuit intents ("Shor for N = 15") and device intents ("a 5 GHz transmon with a 7 GHz readout resonator"). The second family is what makes this an LLM hardware-design tool and not only a circuit generator.

### Loop 3. Hierarchical block library

- Build: block interface on Qualtran bloqs. Qrisp worker for executable modular arithmetic and Shor at general N. Grover with oracles synthesized from a classical description by SyReC. QAOA and VQE templates. Every block ships with a reference oracle and a symbolic cost.
- Build, verification side: compositional certificates. Each block is checked against its oracle, exhaustively on basis states for reversible arithmetic at small width; each pass is checked on the block it touched; a statistical check compares the measured success rate with theory. Add iterative phase estimation with mid-circuit measurement to reach the 2n+3 qubit layout.
- Exit test: "Shor for N = 21" from English produces a circuit in which every block carries a certificate and the simulated output recovers 3 and 7 at the theoretical rate. This is the case the demo could not certify as a whole circuit, so passing it shows the compositional method works. Block trees are preserved in the artifact; nothing above a set width is ever flattened.

### Loop 4. Synthesis and optimization plugins

- Build: plugin bus on Qiskit HighLevelSynthesis. PyZX pass, trasyn and gridsynth for Clifford+T. Each pass wrapped so that it is followed by a check and rolled back on failure.
- Exit test: on a fixed benchmark subset, beat Qiskit optimization level 3 on two-qubit count or T count on a stated share of circuits, with every result certified. This is also the commoditization trip-wire.

### Loop 5. Resource estimation, scale router, v0.1 release

- Build: `qdk.qre` adapter, Qualtran cross-check, versioned hardware profiles (`sc_surface_e3`, `sc_cultivated_yoked_e3`, `na_qldpc_1ms_e3`), simulator router.
- Exit test: reproduce published estimates within stated tolerances (suggested 15% to 25%):

| Target | Published figure | Source |
|---|---|---|
| RSA-2048, surface code | 20 million physical qubits, 8 hours | [Gidney and Ekerå, Quantum 2021](https://quantum-journal.org/papers/q-2021-04-15-433/) |
| RSA-2048, cultivation and yoked codes | under 1 million physical qubits, under a week | [Gidney, arXiv 2505.15917](https://arxiv.org/abs/2505.15917) |
| FeMoco chemistry | about 4 million physical qubits, under 4 days | [Lee et al., PRX Quantum 2021](https://journals.aps.org/prxquantum/abstract/10.1103/PRXQuantum.2.030305) |
| RSA-2048, qLDPC | under 100,000 physical qubits, about a month | [Webster et al., arXiv 2602.11457](https://arxiv.org/html/2602.11457) |
| 256-bit elliptic curve | under 500,000 physical qubits, minutes | [Babbush et al., PRX Quantum 2026](https://journals.aps.org/prxquantum/pdf/10.1103/j3xf-bw18) |

- Demo: "Design a circuit for Shor's algorithm on RSA-2048" returns a block tree and a resource report labelled with its hardware profile, and says plainly that it was not simulated.
- Release: v0.1 on PyPI and at `mathngn.org/qtm_synth` with documentation, CITATION.cff, the benchmark scripts, the five tutorial notebooks from Loops 1 to 5 and the physical hello world.

### Loop 6. Error-correction layer

- Build: memory experiments with Stim, Sinter and PyMatching; code and distance choice written into the sidecar; TQEC for lattice-surgery layouts; qLDPC codes as an option; Lean-checked distance certificates for chosen codes.
- Exit test: a threshold plot reproduced for the rotated surface code; the logical error rate measured by sampling agrees with the model used by the estimator within a stated factor.

### Loop 7. Device targets and architecture sweeps

- Build: device snapshot schema based on QDMI, bridged to Qiskit Target. At least two modalities (superconducting grid, neutral-atom reconfigurable). A sweep tool that varies connectivity, error rates and code, and reports the Pareto front.
- Build, neutral-atom hello world: the programmable-geometry artifact. A four-atom rubidium register inside the published Aquila bounds, with a global pulse, simulated in Bloqade or Pulser, and emitted as a program Amazon Braket accepts. Running it on Aquila is optional and costs money; the price was not checked in this session.
- Exit test: one English request, "compare a heavy-hex and a square-grid machine for 100-qubit QFT", produces a table backed by certified compilations. Second exit test: the four-atom design passes the device bounds check and its simulated blockade behaviour matches theory within a stated tolerance.

### Loop 8. Pulse and physics

- Build: OpenQASM 3 `defcal` emission; transmon models in QuTiP with a Dynamiqs cross-check; gate error and duration fed back into the L4 noise model.
- Exit test: a simulated two-qubit gate whose fidelity and duration, once back-annotated, change the L3 resource estimate in the expected direction, with the numbers logged.

### Loop 9. Physical layout, superconducting first

- Build: target Hamiltonian to layout through GDSFactory QPDK, grown from the Loop 1 hello world to several qubits; QCap and SQuADDS as fast estimators inside the design loop; Palace for sign-off; scqubits and pyEPR for extraction; KLayout rule checks.
- Build, benchmark: QDesignBench v0, a public set of device specifications with solver-backed reference answers and a scoring script, so that any model or agent can be measured on physical design.
- Exit test: "a four-transmon chip with these frequencies and couplings" from English yields a GDS file and an extracted Hamiltonian within a stated tolerance of the request. Second exit test, adapted from the language-model survey: on ten single-qubit specifications, at least eight designs pass the rule check with solver values within 2% of the specification, and the two that do not are reported as failures.
- Why this modality first: it is the one with a complete, permissively licensed open stack today. Photonic layout can reuse the same tooling later. Spin and ion-trap layout are deferred because key solvers are proprietary.

### Loop 10. Certified blocks and v1.0

- Build: a small circuit IR in Lean 4 on Mathlib unitaries; certified versions of the most-used blocks (QFT, adders, small modular multipliers); pipeline outputs matched to certified blocks by the T2 checker.
- Exit test: at least three blocks carry Lean proofs, and the golden designs cite them in their certificates.
- Community and funding in parallel: Unitary Foundation microgrant of $4,000 ([Unitary Foundation](https://unitary.foundation/)); NSF PESOSE Track 1, up to $300K, next deadlines 2 March 2027 and the first Tuesday of September ([NSF 26-506 solicitation](https://www.nsf.gov/funding/opportunities/pesose-pathways-enable-secure-open-source-ecosystems/nsf26-506/solicitation)); scoped issues for unitaryHACK 2027.

### Publishing and teaching track

The second half of the vision is that this should be a breath of fresh air for learners, educators and practitioners. The survey in `research/12_education_outreach.md` found gate-level teaching crowded and the joins between levels almost empty: no open course goes from a stated intent to a verified circuit, from an algorithm to its error-corrected form, or from a resource target down to a chip layout. Those joins are what this tool builds, so the teaching material falls out of the work.

Each loop ships a blog post, a tutorial notebook that runs on a laptop in under a minute, a talk and, where earned, a paper. Titles are working titles.

| Loop | Blog post | Tutorial notebook | Talk | Paper |
|---|---|---|---|---|
| 1 | Why quantum compilers need certificates | Certified Shor for 15; a transmon from specification to layout | Unitary Foundation Quantum Wednesday | arXiv technical note |
| 2 | From plain English to a typed quantum intent | English to intent with a repair loop | openQSE seminar | IEEE Quantum Week workshop paper |
| 3 | Composing certified blocks: Shor for 15 to Shor for 21 | Block certificates | Quantum Wednesday | arXiv preprint |
| 4 | Plugging in synthesizers without lock-in | Synthesis plugins on a benchmark set | openQSE seminar | IEEE Quantum Week technical paper |
| 5 | An RSA-2048 resource estimate on your laptop | Resource budget explorer | IEEE Quantum Week tutorial | JOSS, once the six months have passed |
| 6 | Lowering an algorithm into a surface code | Algorithm to Stim to decoder | Quantum Wednesday | Quantum, software paper |
| 7 | Sweeping machine topologies before fabrication; four atoms on a real machine | Topology sweep; neutral-atom register | openQSE seminar | ACM TQC or IEEE TQE |
| 8 | From gate error budgets to transmon pulses | Pulse and Hamiltonian | University guest lecture | IEEE TQE tutorial article |
| 9 | From an English specification to an open superconducting layout | Specification to GDS, no commercial solver | Open hardware venue | QDesignBench paper |
| 10 | Machine-checked quantum blocks in Lean 4 | Inspect a Lean proof of an adder | Programming-languages venue | v1.0 flagship paper |

Three audiences, one set of material:

- Learners: notebooks that open in a browser, starting above the four-qubit toy ceiling and walking down the stack.
- Educators: modular chapters, slides, and exercises whose answers are checked by the same verifier the tool uses.
- Practitioners: reproducible resource reports, plugin benchmarks, an agent interface, certified blocks.

Site: one Quarto project at `mathngn.org/qtm_synth` holding documentation, notebooks, blog with feed, and slides, built by CI so that every notebook is executed against the tagged release it describes. This is the recommendation of that note; I did not compare site generators myself.

Dates that constrain the first half of 2027, all from the [IEEE Quantum Week 2027 deadlines page](https://qce.quantum.ieee.org/2027/submission-deadlines/): workshop proposals 15 March, tutorial proposals 12 April, technical papers 26 April, workshop papers 2 July, posters 7 June and 12 July. A tutorial proposal built on Loops 1 to 3 is the natural first target.

Seminar series that take outside speakers, as reported in that note: Unitary Foundation Quantum Wednesday ([Unitary Foundation events](https://unitary.foundation/community/events/)) and the openQSE series ([openQSE seminar wiki](https://github.com/openQSE/openqse-admin/wiki/Seminar-Series)).

### What not to build

A new simulator, a new field solver, a custom-trained language model, a hosted hardware brokerage, lab calibration software. Each is either well served already or a distraction from the join.

### Related places the verify defect could recur

- Any wrapper that maps a checker result to a boolean.
- Timeouts on larger circuits, which look like passes if the default is permissive.
- The repair loop: a model told "inconclusive" may change the circuit until the checker happens to answer.
- PyZX reductions, where failure to reduce is inconclusive, not a disproof.
- Physical checks that read a lookup table or a surrogate outside the range it was built for, and still return a number.
- Any physical check whose forward model is the one the designer inverted. It will agree with itself.

## Step 6. Cleanup and open questions

Nothing temporary was left in the project. The three small test builds are kept under `spikes/` on purpose, as the seed of Loop 1. The physical one (`spikes/phys/`) includes its layout file, image and result JSON, not its 3.5 GB environment.

Open items:

1. A run on real neutral-atom hardware in Loop 7 has not been priced or budgeted.
2. There is no fabrication partner yet. Without one, the superconducting track validates against published measured devices only. Contacts are welcome.
3. The first public venue is undecided: an IEEE Quantum Week 2027 workshop proposal (15 March) or tutorial proposal (12 April).

Not verified in this session:

- No hardware was used and no engine comparison was benchmarked.
- The published resource estimates were collected from the literature, not reproduced.
- Loop durations are estimates.
- The root cause of the intermittent `no_information` verdict is unknown; only the workaround was tested.
- Several licenses were read from package metadata and need a proper review before vendoring, Qrisp in particular.
- Model names and scores in the ORNL audit were taken from that paper alone.
- Third test build: the capacitances of the design that meets the specification are extrapolated; Palace was run only on its bundled example, not on our geometry; the dispersive shift, loss and junction capacitance were not modelled; I could not confirm from the image that the resonator's far end is shorted as intended.
- Hardware survey: the scores are a judgement, not a measurement. I confirmed the Braket, SQUILL, openEBL and Palace wheel statements on their own pages. I did not confirm the "96 logical qubits" figure attributed to the neutral-atom architecture paper, QuantWare's terms, or any price.
- Language-model survey: I confirmed the IBM, QCap and RealQ-Bench figures on their own pages. The other papers are cited as the research note reports them.
- Publishing survey: I confirmed the IEEE Quantum Week deadlines and the JOSS rule. The site-generator comparison and the seminar details come from the research note unchecked.
