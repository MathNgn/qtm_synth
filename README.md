# qtm_synth

Quantum computer design tools: describe a quantum circuit or a quantum device in English and get back a design that has been synthesized, checked, simulated where that is possible, costed where it is not, and lowered toward a specific machine.

Part of [MathNgn](https://github.com/MathNgn). Project home: mathngn.org/qtm_synth (planned). License: Apache-2.0.

## Status

Planning stage, 25 December 2026. There is no installable package yet. This repository holds the founding plan, the research notes behind it, and three small test builds that were run to find out where the idea breaks before any production code is written.

## The idea

Two kinds of request, one pattern.

- A circuit request: "I would like a circuit to do Shor's algorithm."
- A device request: "A 5 GHz transmon with a 7 GHz readout resonator."

In both cases a language model turns the English into a typed design intent and proposes a design from pre-verified blocks. A deterministic checker, not the model, decides whether the design is correct. Every artifact is written with a certificate that records the engine, version, configuration and verdict. An inconclusive check counts as a failure.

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
| [`docs/QTM_SYNTH_SHERLOCK_PLAN.md`](docs/QTM_SYNTH_SHERLOCK_PLAN.md) | The plan: architecture, verification ladder, risk register, ten build loops with pass/fail exit tests, publishing track |
| [`docs/sherlock-sessions/`](docs/sherlock-sessions/) | Log of the investigation that produced the plan |
| [`research/`](research/) | Fifteen research notes with sources: compilers and IRs, synthesis engines, simulators, hardware design, language models for quantum, resource estimation, verification, the open-source landscape, a hardware-type survey, language-model-driven hardware design, education and publishing |
| [`spikes/ghz_grover/`](spikes/ghz_grover/) | Test build 1: GHZ and Grover, lowered to two device layouts and checked after every pass |
| [`spikes/shor/`](spikes/shor/) | Test build 2: Shor for N = 15 (all seven bases) and N = 21 |
| [`spikes/phys/`](spikes/phys/) | Test build 3: transmon plus readout resonator, from specification to GDS layout to Hamiltonian to check |

## What the test builds showed

These are exploratory runs on one machine, not benchmarks. Details and caveats are in the plan and in `research/09`, `09b` and `13`.

- GHZ, Grover and Shor for N = 15 went from intent to device-level circuits with every lowering certified by an equivalence checker. Shor for N = 15 used 12 qubits.
- The equivalence checker, MQT QCEC 3.12.1, intermittently returned no verdict with its default parallel configuration. A sequential configuration removed the problem in the runs made. The root cause was not found. This is why the plan treats "no verdict" as a failure.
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

It is early. Issues and discussion are welcome, especially corrections to the research notes and reports of the checker behaviour described above on other platforms. Code contributions will make more sense once Loop 1 has landed.

## Use of AI

The plan, the research notes and the test-build code in this repository were produced with substantial help from AI research and coding assistants, directed and reviewed by Alan Coppola. Sources are cited inline in the notes. Claims that were not independently checked are listed as such in the plan.

## License

Apache License 2.0. See [`LICENSE`](LICENSE). Third-party engines keep their own licenses; none of their code is vendored here.
