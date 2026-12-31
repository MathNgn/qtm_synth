# qtm_synth

Quantum computer design tools. The goal: describe a quantum circuit or a quantum device in English and get back a design that has been synthesized, checked, simulated where that is possible, costed where it is not, and lowered toward a specific machine. Version 0.1 does the circuit half of that, on generic coupling graphs, for five designs.

Part of [MathNgn](https://mathngn.org). [Try the recorded circuit tutorial](https://mathngn.pplx.app/quantum/index.html). License: Apache-2.0.

## Status

Version 0.1 development build, 26 December 2026. Install from source; there is no PyPI release. Nothing here has run on hardware.

Historical benchmark results from the December 26 development build, measured on one machine, not a rerun of the current source (details and commands in [`bench/results/`](bench/results/)):

- Five designs go from an English sentence to a device-level circuit with an equivalence check after every lowering stage: GHZ, phase estimation, QAOA for MaxCut, Grover search with a minimized oracle, and Shor order finding for small N.
- 116 of 116 design-by-target runs certified on four coupling graphs (line, grid, heavy-hex, all-to-all) with the right answer in simulation.
- 450 of 456 MQT Bench runs certified (38 circuits, 3 to 16 qubits). The six failures are one 12-qubit QAOA circuit whose mapping check came back "probably equivalent" within the 10 seconds allowed. Anything short of "equivalent" or "equivalent up to global phase" counts as a failure.
- 114 of 114 deliberately corrupted circuits were rejected in the benchmark run, and `qtm-synth selftest` repeats the exercise for every design.
- An independent adversarial review injected 10 kinds of fault into 5 designs on 2 targets at 2 stages (200 runs). The eight other kinds of fault were rejected in every run (160 of 200). The 40 runs that passed were the two cases that should pass or cannot be seen: a pure global phase, and a rotation of 1e-9 rad, which is below the checker's tolerance. The same review found four serious gaps elsewhere; see [What a certificate does not tell you](#what-a-certificate-does-not-tell-you).

What does not work, or is not done:

- A whole-circuit equivalence check stopped being practical somewhere between about 500 and 3,000 two-qubit gates on the arithmetic circuits tried here, with a two-minute budget. Longer circuits are certified block by block. In that mode the checker never sees the whole circuit; equivalence of the whole follows from the block verdicts by composition, and the certificate says so.
- Shor is limited to N of at most 6 bits. The default multiplier construction is a teaching form that does not scale. The scalable adder-based form (`arith=qft_adder`) is certified block by block for N = 15 and N = 21 only.
- The rules-based English parser is conservative and still imperfect. On a blind set of 40 requests written by a different model, 13 were parsed exactly, 13 correctly drew a question, 12 drew a question they did not need, and 2 were built from a silent default. On an earlier independent set of 40 it had 6 silent defaults before a round of fixes. After the fixes the three sets stand at 0, 0 and 1 silent defaults, but those numbers were measured after looking, so the blind figure is the one to trust. Always read the echoed intent before trusting a run.
- The model-backed parser has been tested with recorded and stub responses only.
- Targets are generic graphs, not calibrated devices. No noise, no error correction, no resource estimation, no pulse or chip level in the package yet. Those are later loops in the plan.

## Quick start

```bash
git clone https://github.com/MathNgn/qtm_synth && cd qtm_synth
python -m venv .venv && . .venv/bin/activate
pip install -e ".[all]"

qtm-synth list
qtm-synth design "estimate the phase 0.3125 to 5 bits on a heavy-hex device" -o runs/qpe
qtm-synth design "factor 15 with Shor's algorithm" -o runs/shor15
qtm-synth check runs/qpe          # rebuild from the intent and repeat the checks on the files on disk
qtm-synth selftest                # corrupt a stage of every design; each must be rejected
qtm-synth oracle "0,3,5,7" -n 3   # minimize a Boolean function and build its phase oracle
python -m pytest -q -m "not slow"
```

The runs recorded here used Python 3.14 on Linux x86-64 with Qiskit 2.6.3, qiskit-aer 0.18.4 and MQT QCEC 3.12.1.

Abridged output of the second command:

```
design      qpe  {"precision": 5, "phase": 0.3125, "unitary": "phase"}
target      heavy_hex (6 qubits, 5 edges), optimization level 2
reference   pass
logical     6 qubits, 25 gates, depth 10
stage       synthesis                   27 two-qubit, depth    36   check: equivalent_up_to_global_phase
stage       mapping                     47 two-qubit, depth    69   check: equivalent_up_to_global_phase
stage       cleanup                     47 two-qubit, depth    69   check: equivalent  (not kept)
end to end  equivalent_up_to_global_phase; matrix cross-check agrees
simulation  2000 shots, noiseless; top outcomes {'01010': 2000}
answer      ok: phi_hat = 10/32 = 0.312500, target phi = 0.312500
verdict     CERTIFIED   (4 equivalence checks)
```

A run writes a folder with `intent.json`, the logical and lowered circuits as OpenQASM 3 and as text and PNG drawings, one OpenQASM file per stage, the coupling graph as a PNG, a Mermaid diagram of the pipeline, `report.md`, and `certificate.json`.

## How it works

```
English  ->  typed intent (JSON)  ->  logical circuit  ->  synthesis  ->  mapping  ->  cleanup  ->  certificate
                                         |                    |            |            |
                                   reference check        equivalence check after every stage
```

- The language front end, whether rules or a model, may only write the typed intent. Everything after that is ordinary code with recorded seeds; no model is involved.
- The logical circuit is compared with closed-form mathematics before anything else (the reference check).
- Every stage output is compared with its input by MQT QCEC. Only `equivalent` and `equivalent_up_to_global_phase` pass. "Probably equivalent", "no information" and a timeout are failures.
- Optimizers are not trusted. A plugin pass (PyZX, for example) is kept only if its output is certified and no worse. The oracle minimizer's covers are re-verified against the truth table; this caught wrong covers from one of the minimizers during development.
- The certificate records tool versions, a checksum of every circuit file, every verdict, and two lists: what it establishes and what it does not.
- `qtm-synth check` does not trust the certificate. It builds the logical circuit again from the intent, repeats the reference check, repeats the equivalence check on every kept stage (or every block), and compares `lowered.qasm`, the file you would run, with the rebuilt circuit and the expected readout wires. It reads the recorded answer check; it does not repeat the simulation.

Other entry points: `qtm-synth mcp` starts a Model Context Protocol server so that an agent can call the same pipeline, and [`skills/qtm-synth/SKILL.md`](skills/qtm-synth/SKILL.md) tells an agent how to use it. [`tutorials/`](tutorials/) has an executed notebook that walks through all of this.

## Reading the three results

- **Circuit:** `certified` covers the reference on the specified input and the checked lowering, not a translation of the English.
- **Expected performance:** `quality_check` compares the MaxCut expected cut with random assignment. Equal performance is not an improvement, but is not a circuit error. Other designs without a comparison report “not evaluated.”
- **Sample:** `answer_ok` reports the design's test on the measured counts. For MaxCut it asks whether an optimal cut appeared. For GHZ it checks allowed strings, not coherence. A skipped sample has value `null`, not success.

Overall `ok` requires certification and a passing sample, not a performance gain.
Replay reports `certified` separately from overall `ok` and labels recorded results;
it does not run a new sample. The OpenQASM 3 importer is a base dependency.
For phase units and unsupported requests see the [English guide](docs/ENGLISH_FRONT_END.md#physical-assumptions).

## What a certificate does not tell you

These limits come from the adversarial review of this build. The main ones are also written into every certificate.

- Tolerance. The checker accepts differences below its numerical thresholds (1e-8 in MQT QCEC's default configuration). In tests an extra rotation of 3e-8 rad was rejected and one of 2e-8 rad was accepted. Whether an error confined to a small part of a wide circuit can hide above that level has not been tested.
- Global phase. Verdicts are up to one overall phase. That is right for a whole circuit and not enough for a block that will be used under a control.
- The reference check tests a design on its specified input, not as a full unitary. A gate that does nothing on that input passes: a controlled gate in front of a GHZ circuit whose control is zero, a trailing Z on a phase-estimation register that ends in a basis state, 15 of 22 single-gate deletions tried in the two multipliers of Shor for 15 (14 of 16 in the first, which only ever sees the input 1). The lowering then faithfully preserves the wrong circuit.
- A certified lowering is not a useful answer. Shor for 15 with base 14 lowers correctly and yields no factors. The run reports `certified` and `answer_ok` separately, and `ok` requires both.
- The certificate is not signed. Its checksums catch edits to a run. They cannot tell a run from a complete, valid run for a different intent.
- The certificate binds circuits to the typed intent, not to the English sentence.
- Block-by-block runs: the checker never sees the whole circuit (see Status).

## The idea

Two kinds of request, one pattern.

- A circuit request: "I would like a circuit to do Shor's algorithm."
- A device request: "A 5 GHz transmon with a 7 GHz readout resonator."

In both cases the plan is that a language model turns the English into a typed design intent and proposes a design from pre-verified blocks. In version 0.1 the front end writes only the typed intent and the five designs are hand-written builders. A checker, not the model, decides whether each step preserved the circuit. Every artifact is written with a certificate that records the engine, version, configuration and verdict. An inconclusive check counts as a failure.

`qtm_synth` is a thin orchestration layer over existing open engines. It does not contain a new compiler, simulator, field solver or language model.

| Level | What it describes | Engines planned |
|---|---|---|
| L1 Intent | Algorithm or device, sizes, target, error budget | Any language model with structured output |
| L2 Logical | Hierarchical blocks, then a logical circuit | Qualtran, Qrisp, Qiskit |
| L3 Fault-tolerant | Code, distance, magic states, schedule | Microsoft `qdk.qre`, Stim, Sinter, PyMatching |
| L4 Native | Gate set, connectivity, layout on a device | Qiskit transpiler, PyZX, MQT QCEC as the gate |
| L5 Pulse | Calibrations and schedules | QuTiP, Dynamiqs |
| L6 Physical | Chip geometry and extracted Hamiltonian, or atom positions and pulses | gdsfactory QPDK, scqubits, Palace, Bloqade, Pulser |

First hardware target: superconducting transmon chips. Second: neutral atoms.

## What is in this repository

| Path | Contents |
|---|---|
| [`src/qtm_synth/`](src/qtm_synth/) | The package: intent, designs, lowering, verification, certificates, diagrams, English front end, MCP server, oracle optimization |
| [`tests/`](tests/) | Unit, pipeline, fault-injection and tutorial tests |
| [`tutorials/`](tutorials/) | Tutorial 1, English to certified circuit, as an executed notebook and as Markdown |
| [`bench/`](bench/) | MQT Bench runner, design-by-target matrix, Metriq export (local only), results |
| [`examples/`](examples/) | Oracle cover study; small probes on SHA-256 Boolean blocks and elliptic-curve resource counts |
| [`docs/QTM_SYNTH_SHERLOCK_PLAN.md`](docs/QTM_SYNTH_SHERLOCK_PLAN.md) | The plan: architecture, verification ladder, risk register, ten build loops with pass/fail exit tests, publishing track |
| [`docs/sherlock-sessions/`](docs/sherlock-sessions/) | Log of the investigation that produced the plan |
| [`research/`](research/) | Sixteen research notes with sources: compilers and IRs, synthesis engines, simulators, hardware design, language models for quantum, resource estimation, verification, the open-source landscape, a hardware-type survey, language-model-driven hardware design, education and publishing, and where certified circuits could help the review of post-quantum signature proposals |
| [`spikes/ghz_grover/`](spikes/ghz_grover/) | Test build 1: GHZ and Grover, lowered to two device layouts and checked after every pass |
| [`spikes/shor/`](spikes/shor/) | Test build 2: Shor for N = 15 (all seven bases) and N = 21 |
| [`spikes/phys/`](spikes/phys/) | Test build 3: transmon plus readout resonator, from specification to GDS layout to Hamiltonian to check |

## What the earlier test builds showed

These are exploratory runs on one machine, not benchmarks. Details and caveats are in the plan and in `research/09`, `09b` and `13`.

- GHZ, Grover and Shor for N = 15 went from intent to device-level circuits with every lowering certified by an equivalence checker. Shor for N = 15 used 12 qubits.
- The equivalence checker, MQT QCEC 3.12.1, intermittently returned no verdict with its default parallel configuration in these builds. A sequential configuration removed the problem in the runs made. The root cause was not found, and a later run of 450 circuit pairs with the default configuration did not reproduce it. The package uses the sequential configuration and treats "no verdict" as a failure.
- Shor for N = 21 (24 qubits, built with Qrisp) factored correctly on the simulator, but the whole circuit could not be certified in the time allowed. The plan therefore certifies block by block instead of whole circuits.
- The physical build turned a specification (5.0 GHz qubit, −250 MHz anharmonicity, 7.0 GHz resonator, 80 MHz coupling) into a layout file and an extracted Hamiltonian. The design that meets every target is reported as "pass, not certified", because its capacitances were extrapolated beyond the range covered by field-solver data. The check in that build also shares its model with the designer, so it is a round trip and not an independent verdict. The plan requires sign-off by a separate solver run.

## Running the test builds

Each directory has its own `requirements.txt`. Use a separate virtual environment for each; the dependency sets differ.

```bash
# Test build 1: GHZ and Grover
cd spikes/ghz_grover
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q test_spike.py

# Test build 2: Shor
cd spikes/shor
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests

# Test build 3: transmon and readout resonator
cd spikes/phys
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests
python run_chain.py        # writes out/report.json, a GDS file and a PNG
```

Notes:

- The runs recorded here used Python 3.14 on Linux x86-64, CPU only.
- Qrisp 0.9.10 declares Python below 3.14, so on 3.14 pip installs Qrisp 0.8.2. The Shor build was run with 0.8.2.
- `gmsh` needs system OpenGL libraries. On Debian or Ubuntu: `apt-get install libglu1-mesa libxcursor1 libxinerama1 libxft2`.
- `test_spike.py` in build 1 uses the checker's default configuration on purpose, so it can fail intermittently. `test_qcec_flake.py` isolates that behaviour.

## Roadmap

Ten loops, each with an exit test that passes or does not. Full text in the plan.

1. Walking skeleton: five hand-written golden designs, certified on two targets, plus a physical "hello world" transmon
2. English front end: typed intent, clarifying questions, repair loop, agent interface
3. Hierarchical block library with block-by-block certificates; Shor for N = 21
4. Synthesis and optimization plugins
5. Resource estimation, scale router, v0.1 release
6. Error-correction layer
7. Device targets, architecture sweeps, first neutral-atom design
8. Pulse and physics
9. Physical layout for superconducting chips and a public design benchmark
10. Machine-checked blocks in Lean 4, v1.0

Every loop is meant to ship a blog post, a tutorial notebook that runs on a laptop, a talk and, where earned, a paper.

## Contributing

It is early. Issues and discussion are welcome, especially corrections to the research notes and reports of the checker behaviour described above on other platforms. Good first contributions: a request the English parser misreads, a circuit the checker cannot decide, a new design with its reference check.

## Use of AI

This work is AI-assisted and AI-generated using Perplexity Computer, with Anthropic, Google, and OpenAI models, under the direction of Alan J. Coppola. Errors remain the author's. Sources are cited inline in the notes. Claims that were not independently checked are listed as such in the plan.

## License

Apache License 2.0. See [`LICENSE`](LICENSE). Third-party engines keep their own licenses; none of their code is vendored here.
