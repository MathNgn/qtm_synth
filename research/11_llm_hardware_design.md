# 11 — LLM- and agent-driven design of quantum hardware (state as of 25 Dec 2026)

This note covers the hardware side of qtm_synth, abstract and physical. My earlier note (05) covered LLMs writing circuits. One pattern recurs below: every system with credible numbers pairs an LLM proposer with a deterministic evaluator. Systems scored only by an LLM judge or by a demo have no quantitative evidence.

## Survey: what exists

### (a) Abstract hardware: architecture, QEC, factories, layout

| System | Input → output | Verification | Measured result | Availability |
|--|--|--|--|--|
| IBM OpenEvolve QEC | BB-code family → algebraic code candidates | Exact distance certification | 465 new codes, incl. [[288,50,8]] (prior k record 16) in 140 h for ~US$400 of LLM calls ([blog](https://algorithmicsuperintelligence.ai/blog/openevolve-qec/), [IBM Research](https://research.ibm.com/blog/ai-for-qec)) | OpenEvolve open source ([QCR](https://quantumcomputingreport.com/ibm-is-using-ai-to-help-identify-new-quantum-error-correction-codes/)) |
| OmniQEC (NTU) | Qubit budget → qLDPC code + syndrome circuit + decoder | Circuit-level logical error rate via decoder simulation | Beats [[72,12,6]] and [[144,12,12]] BB codes at 98 and 240 physical qubits ([arXiv 2607.25865](https://arxiv.org/abs/2607.25865)) | Paper |
| Structured Concept Evolution (MPL) | Mutation grammar → lifted-product code families | BP+OSD under code-capacity noise | Competitive families incl. non-abelian groups, using GPT-5.4-mini/nano ([arXiv 2606.24808](https://arxiv.org/abs/2606.24808v1)) | Paper |
| Agentic FunSearch FT circuits (MPL) | Code + task → Clifford-circuit program | Exhaustive fault-tolerance verifier | FT state prep, logical gates, code switching, up to the [[144,12,12]] gross code ([arXiv 2611.18504](https://arxiv.org/html/2611.18504)) | Paper |
| Magic-state factory search (IBM/NIST/MIT) | Symmetry group → syndrome sets → factory | Deterministic solver + independent verification | 699 factory classes, 564 new; [[1715,287,6]] is the smallest pure-T factory with γ<1 ([arXiv 2610.06535](https://arxiv.org/pdf/2610.06535)) | Agent briefs and open repository promised |
| Lean-verified nonadditive codes | Spec → codes with transversal gates | Lean proof | 14,116 certified codes ([PRX Intelligence](https://journals.aps.org/prxintelligence/abstract/10.1103/vn2w-p188)) | Catalog released |
| Gu, Kemeny, Yelin, Lukin | Arithmetic primitive → reversible circuit | Independent evaluator | Better Toffoli and qubit counts in 7 of 8 tasks ([arXiv 2610.22367](https://arxiv.org/abs/2610.22367)) | Paper |
| Google kickmix / Kaggle | FT bottleneck subroutine → compiled circuit | Fuzz testing of classically simulable structure at 60 B gates/s/core ([Google OSS](https://opensource.googleblog.com/2026/10/announcing-verifiable-quantum-circuit-compilation-competition-on-kaggle.html)) | Agents improved on published baselines ([arXiv 2610.23832](https://arxiv.org/html/2610.23832)); US$150k prize pool ([QCR](https://quantumcomputingreport.com/google-quantum-ai-launches-150k-kaggle-competition-to-compress-fault-tolerant-quantum-circuits-using-ai-agents/)) | kickmix open in Qualtran |
| Qubrio (UCSD/QuEra, NeurIPS '26) | Circuit + neutral-atom array → placement, AOD routing, schedule | Deterministic constraint verifiers + hardware simulator | 4.7× runtime and 1.3× fidelity vs the best prior compiler ([arXiv 2611.02269](https://arxiv.org/html/2611.02269)) | [Code](https://github.com/crosaa/Qubrio/blob/main/README.md) |
| Agentic topological-code mapping | Target QEC Hamiltonian + device model → device parameters | Lean proof of isolated low-energy code space within tolerance | 8-qubit toric code on a driven superconducting device model ([arXiv 2611.03329](https://arxiv.org/html/2611.03329v1)) | Paper |
| IBM HLS agent factory | Relay-BP decoder C++ → HLS variants for the decoder chip | Correctness checks + HLS estimates | 52× latency cut for ~$26 with open models; 204× with proprietary ones ([IBM](https://www.ibm.com/downloads/documents/us-en/17f55bd44d44b0e3)) | Paper |
| AutoQuREO | Stack config → multi-objective design-space exploration | Resource-estimation models (no LLM) | Case studies only ([arXiv 2608.12936](https://arxiv.org/html/2608.12936)) | Paper |

### (b) Physical hardware: layout, inverse design, EM, control, calibration

| System | Input → output | Verification | Measured result | Availability |
|--|--|--|--|--|
| SQuADDS + MCP | Target Hamiltonian → matching geometry + Qiskit Metal code | Database of simulated designs, some experimentally validated ([arXiv 2312.13483](https://arxiv.org/html/2312.13483)) | 52 MCP tools ([releases](https://github.com/LFL-Lab/SQuADDS/releases)) | MIT ([LICENSE](https://raw.githubusercontent.com/LFL-Lab/SQuADDS/master/LICENSE)) |
| QCap (in SQuADDS) | GDS → Maxwell capacitance matrix | Ansys Q3D comparison | 9-qubit chip in 12 s vs 19.9 h in Ansys, sub-percent error; 100-qubit chip in 3.4 min ([arXiv 2611.22057](https://arxiv.org/abs/2611.22057)) | Open weights on [HF](https://huggingface.co/SQuADDS/QCap), free API |
| Inverse transmon design (Fermilab/NVIDIA/USC) | (f01, α) → layout parameters | EM solver | 97% usable; 0.73% frequency and 1.58% anharmonicity error; ~2000× faster ([arXiv 2607.20795](https://arxiv.org/abs/2607.20795v2)) | Paper |
| QuDeS | Schematic → layout → DRC → Palace/Ansys → parameters; Claude Code drives the app | DRC, EM solve, LOM/EPR | Tool only, no agent benchmark ([GitHub](https://github.com/LFL-Lab/QuDeS)) | Apache-2.0 ([LICENSE](https://raw.githubusercontent.com/LFL-Lab/QuDeS/main/LICENSE)) |
| Silicofeller Quantum Studio | Prompt → routed chip → GDS via MCP | Geometry DRC/LVS; GDS re-read in KLayout. Its docs say "`gds_verified`… not that it is ready for fabrication: junctions are not drawn and there is no foundry rule deck" ([MCP tools](https://silicofeller.com/docs/integrations/mcp-tools.html)) | No published accuracy numbers | Commercial, hosted |
| Quantum Metal 0.10 | Python API for agents; `validate()` DRC loop ([orchestration](https://qiskit-community.github.io/qiskit-metal/orchestration.html)) | Shape DRC; GDS-level DRC left to KLayout ([roadmap](https://qiskit-community.github.io/qiskit-metal/roadmap.html)) | AI agents rebuilt ETH's 17-qubit surface-code chip with human review ([example](https://qiskit-community.github.io/qiskit-metal/circuit-examples/F.Small-quantum-chips/53-Wallraff_17Qubit_SurfaceCode.html)) | Open source |
| cqed-design-ai, AgentQ | Spec → Metal layout → Sonnet/FDTD sim | EM simulation | Hackathon/prototype stage ([cqed-design-ai](https://github.com/kpezeshki/cqed-design-ai), [Metal showcase](https://qiskit-community.github.io/qiskit-metal/built-with-metal.html)) | GitHub |
| Duke/UMD ARTIQ agent | Natural-language goal → native ARTIQ code on trapped ions | dax.sim simulation + per-device bounds gate tokens; human tokens for sensitive actions | Built a full calibration stack; closed a B-field feed-forward loop with operator guidance ([arXiv 2606.27231](https://arxiv.org/abs/2606.27231), [QST](https://dx.doi.org/10.1088/2058-9565/aec8a9)) | Paper |
| qibocal-mcp (TII) | Agent ↔ Qibocal calibration graph | Hardware measurement; git-versioned accepted states | 5-qubit chip: EPC ≈1e-3 on all qubits, CZ on all 4 pairs ([arXiv 2612.01515](https://arxiv.org/html/2612.01515)) | Open source (Qibocal [Apache-2.0](https://raw.githubusercontent.com/qiboteam/qibocal/main/LICENSE)) |
| Quantum Machines Quanta | Raw QPU → calibrated gates | Hardware measurement | 99.9% median 1Q, 98.7% 2Q fidelity on unseen QPUs ([QM](https://www.quantum-machines.co/press-release/quanta-agentic-ai-quantum-control/)) | Commercial, vendor-reported |
| Q-CTRL Boulder Opal | Cold-start QPU → calibrated device (physics-informed state machine, not "blanket LLMs") | Hardware | 21-qubit device, 1Q median 0.9988 ([Q-CTRL](https://q-ctrl.com/blog/scaling-quantum-autonomy-with-nvidia-ising)) | Commercial |
| Conductor Quantum | Agents design calibration routines in simulation, rescue hardware runs | Hardware | Calibrated LBNL's 20-qubit QPU ([blog](https://blog.conductorquantum.com/p/conductor-automates-calibration-of)) | Commercial |
| QpiAI VLM calibration | Plots → parameters in a scqubits-grounded simulator | Hidden-truth parameters + measured gate fidelity | Worst-case CZ fidelity 0.678 → 0.787 over 6 iterations ([arXiv 2607.03193](https://arxiv.org/html/2607.03193)) | Paper |
| VF-QCTRL | Control goal → LLM-proposed analytic pulse ansatz, then numerical refinement | Simulated fidelity | ([arXiv 2605.26021](https://arxiv.org/html/2605.26021v1)) | Paper |
| RL pulse design (non-LLM) | System parameters → pulses | Lindblad simulation; some on hardware | PPO 99.97% ideal / 98.9% noisy ([IEEE](https://ieeexplore.ieee.org/document/11806175/)); hardware RL gates up to 3× faster than DRAG ([review](https://arxiv.org/html/2601.18953)) | Various |
| RealQ-Bench | 20 lab workflows | Executable verifiers, no LLM judge | Mean 0.31; top 0.587 (GPT-6.3 Astra+Codex); family means: calibration 0.10, synthesis 0.15 ([arXiv 2612.34082](https://arxiv.org/html/2612.34082), [HF](https://huggingface.co/datasets/RealQ-Bench/RealQ-Bench)) | Public dataset |

### Classical-EDA analogues with measured results

- **Digital RTL.** VerilogEval-Human scores reached 97.2% for ChipCraftBrain ([arXiv 2604.19856](https://arxiv.org/html/2604.19856)) and 97.4% for VeriMA ([arXiv 2612.23601](https://arxiv.org/abs/2612.23601v2)). GPT-4o was at 63% in 2024 ([ACM](https://dl.acm.org/doi/pdf/10.1145/3718088)). Hyperparameters move scores by up to 25.5 points, which is more than the gap between models ([arXiv 2604.17102](https://arxiv.org/abs/2604.17102)).
- **Commercial digital agents.** Cadence ChipStack cut verification time by up to 4× at Tenstorrent ([Cadence](https://newsroom.cadence.com/press-releases/press-release-details/2026/Cadence-Unleashes-ChipStack-AI-Super-Agent-Pioneering-a-New-Frontier-in-Chip-Design-and-Verification-02-10-2026/default.aspx)). Its RTL agent reports −24% area and −18% power versus raw LLM output ([Cadence](https://newsroom.cadence.com/press-releases/press-release-details/2026/Cadence-Expands-ChipStack-AI-Super-Agent-with-a-New-Agent-for-RTL-Generation-and-Early-PPA-Optimization/default.aspx)).
- **Analog.** On the AnalogCoder benchmark, SPICE-verified pass@1 rose to 97.4 with AnalogAgent on GPT-5 ([arXiv 2603.23910](https://arxiv.org/html/2603.23910)). AnalogTriage reached 100% versus 66.3% for a plain Codex agent ([arXiv 2612.23942](https://arxiv.org/html/2612.23942)).
- **Lesson for us.** Classical EDA reached these levels because SPICE, simulators and formal equivalence checking served as cheap oracles. Physical layout is still far less mature than RTL.

## (1) Where LLMs demonstrably help, and where they don't

**Demonstrated** (a deterministic oracle confirms the results):
- QEC code discovery, fault-tolerant gadget synthesis and magic-state factory search, all checked by exact or exhaustive verifiers.
- Fault-tolerant arithmetic compilation (kickmix, Gu et al.).
- Hardware-constrained compilation (Qubrio; compile tasks at 4/4 in RealQ-Bench).
- Decoder-hardware design-space exploration via HLS.
- Supervised calibration on real chips (qibocal-mcp, ARTIQ agent, Quanta, Conductor).

**Partly demonstrated.** Geometry targeting works through retrieval and neural surrogates (SQuADDS, QCap, inverse design). The LLM's role there is orchestration, and the accuracy comes from the surrogate.

**Unproven:**
- Prompt-to-fab-ready chips. Silicofeller itself disclaims fab readiness.
- Full-chip EM closure, including crosstalk, box modes and packaging.
- Agents interpreting noisy measurements: calibration 0.10 and inference 0.17 in RealQ-Bench ([agihunt summary](https://agihunt.info/en/papers/2612.34082)).
- Fabrication-aware design using foundry rule decks.
- Non-superconducting physical layout (spins, ions, atoms). [zenDot](https://www.qubitsok.com/papers/2608.16048) for spin TCAD is early.

## (2) Verification oracles at each level

| Level | Oracle that plays the role of equivalence checking | Cost |
|--|--|--|
| Logical / FT circuits | Stabilizer simulation, exhaustive FT check, kickmix fuzzing, Lean | Cheap to moderate |
| QEC code | Exact distance; circuit-level LER via Stim + decoder; BP+OSD | Moderate |
| Architecture / resources | Resource estimator agreement; constraint checkers (Qubrio-style) | Cheap |
| Device Hamiltonian | Extracted (f01, α, χ, g) within tolerance of target via LOM/EPR/scqubits; Lean low-energy-subspace check | Moderate |
| EM | Agreement between two solvers (Palace vs Q3D/HFSS, or QCap vs Palace) with a mesh-convergence criterion | Expensive |
| Layout / fab | DRC (KLayout deck), LVS of drawn metal against the netlist, GDS round-trip | Cheap |
| Pulse / control | Simulated gate fidelity under Lindblad dynamics plus robustness sweep; hardware bounds simulation (dax.sim) | Cheap to moderate |
| Calibration | Hidden-truth simulator (QpiAI, RealQ-Bench), then measured EPC/RB on hardware | Hardware |

## (3) Open gap qtm_synth could own

No open-source project yet chains intent → architecture → QEC → device Hamiltonian targets → layout → EM-verified extracted parameters with a machine-checkable pass/fail certificate at every hop. The pieces exist, mostly under permissive licenses: Quantum Metal, SQuADDS/QCap (MIT), QuDeS and Palace (Apache-2.0), Stim, and Qibocal (Apache-2.0). Commercial players (Silicofeller, Classiq, QM, Q-CTRL) are closed and validated only by their vendors. There is also no benchmark for the physical-design stage comparable to VerilogEval or AnalogCoder; RealQ-Bench covers lab operation, not layout.

qtm_synth could own two things:
- A verified "design-to-Hamiltonian" flow.
- A public QDesignBench: target spec → GDS, scored by DRC plus solver-extracted parameters within tolerance.

## (4) Demo ideas, ranked by feasibility for 1–3 people

1. **Spec-to-transmon-qubit-and-readout, EM-verified.** The LLM parses a spec (f01=5.0 GHz, α=−220 MHz, readout 7.0 GHz, χ target), queries SQuADDS via MCP, emits Quantum Metal code, then runs `validate()`, KLayout DRC, QCap and an open Palace eigenmode solve. It repairs on failure.
   **Pass:** DRC clean; Palace-extracted f01, α and resonator frequency within 2% of target, and QCap within 2% of Palace; at least 8 of 10 random specs pass without human edits.
2. **Agentic QEC-to-layout mapper.** Given a code (surface d=3 or a small BB code) and a coupling-graph family (grid, heavy-hex), the agent proposes qubit placement and a syndrome schedule.
   **Pass:** Stim circuit-level logical error rate at p=1e-3 is no worse than the reference hand layout within a 95% CI; all couplers obey the degree and length constraints; the schedule passes Stim's detector-error-model check.
3. **Verified pulse-plus-calibration twin.** The LLM proposes analytic pulse ansätze (VF-QCTRL style) for CZ on the demo-1 device Hamiltonian. It then calibrates against a hidden-truth scqubits simulator.
   **Pass:** simulated CZ fidelity ≥0.99 under ±2% parameter drift; recovered parameters within 1% of hidden truth; no out-of-bounds amplitude, enforced by a bounds gate.

## Top risks

1. **Surrogate overconfidence.** QCap- and SQuADDS-level accuracy holds only in-distribution, and novel geometries need a full EM solve, which is slow. Mitigation: always confirm with a second solver.
2. **Simulation-to-fab gap.** Junction variation, TLS loss and packaging modes are not in any oracle. Without fab partners, results stop at "simulated." The QpiAI authors flag a similar gap between simulation and deployment ([arXiv 2607.03193](https://arxiv.org/html/2607.03193)).
3. **Vendor-reported calibration claims and fast-moving closed competitors.** Quanta, Boulder Opal and Silicofeller could set expectations we cannot reproduce. Scope qtm_synth to design plus simulation, not hardware operation.

## Unverified / open questions

- I did not check licenses for the Quantum Metal, cqed-design-ai, Qubrio or AgentQ repositories: the LICENSE fetch returned 404 at the default path and the GitHub API was rate-limited.
- Silicofeller's accuracy and its link to the separate "SilicoFeller" site ([qbeta-v2](https://qbeta-v2.vercel.app/)) are unclear.
- Quanta's fidelity figures are only in QM's press release.
- I could not confirm whether the magic-state factory repository is public yet.
- I did not read the full Qubrio or OmniQEC methods, so the baselines are taken from their abstracts.
- The separate "Google agentic verifiable compilation" item is the kickmix/Kaggle paper above; I found no other Google system.
