# 13 — Physical-layer feasibility spike: intent → transmon + readout → GDS → parameters → Hamiltonian → check

Date: 25 Dec 2026. Sandbox: Linux x86-64, CPU only, no Ansys.
Code: `spikes/phys/` (venv in `.venv/`, not for copying).

## Bottom line

The whole chain installs and runs on this CPU sandbox in Python 3.14.8. The run went: typed intent JSON → scqubits EJ/EC solve → qpdk/gdsfactory GDS + PNG → capacitances from qpdk's bundled Palace FEM tables plus analytic CPW and a local 2-D FEM cross-check → scqubits Hamiltonian (dressed f01, α, f_r, χ) → `check(intent, design)`. The pytest suite has 7 tests, including two negative controls, and all pass (`7 passed in 17.00s`).

There is one caveat that matters. The only design that meets all four targets needs a 55 µm coupling plate. qpdk's precomputed FEM grid covers only 300–394 µm, so that design's capacitances are a linear extrapolation. `check` therefore reports it as pass but not certified. The design that stays inside the FEM grid (394 µm plate) fails on g: 180 MHz against a target of 80 MHz.

An unexpected finding: the Palace FEM solver now ships as a pip wheel (`palace-solver`). It installed in 4 s, and its spheres electrostatic example ran here in 10.7 s. That gives an obvious next step: simulate the extrapolated geometry directly. I have not done that yet.

## Intent and assumptions

Intent: `{"device":"transmon_readout","f01_GHz":5.0,"anharmonicity_MHz":-250,"resonator_GHz":7.0,"g_MHz":80}`.

Assumptions I made, since none were specified:
- Process: qpdk default CPW (w = 10 µm, s = 6 µm), 500 µm substrate, εr = 11.45, metal t = 0.2 µm.
- Qubit: qpdk `double_pad_transmon` (250×400 µm pads, 15 µm gap) capacitively coupled through a `plate_capacitor_single` (20 µm × L) to a λ/4 CPW resonator that is shorted at its far end.
- The junction is modelled as a linear inductor LJ (the junction's own capacitance is set to 0).
- Tolerances in `check`: f01 ±20 MHz, α ±25 MHz, f_r ±20 MHz, g ±15%.
- `certified=True` requires every capacitance to come from an FEM table lookup, with no extrapolation.

## Install results

The venv is `spikes/phys/.venv` on Python 3.14.8. 3.14 worked, so 3.13 was not tried.

| Package | Version | Result |
|---|---|---|
| scqubits | 5.0 | OK (pip 19 s) |
| gdsfactory / kfactory / klayout | 9.51.0 / 3.0.4 / 0.30.14 | OK (pip 24 s) |
| qpdk (quantum-rf-pdk) | 0.4.4 | OK. Models first failed with `QPDK models could not be loaded (No module named 'jax')`; fixed by `pip install "qpdk[models]"` (jax/jaxlib 0.9.2, sax 0.18.2) |
| qutip | 5.4.0 | OK (installed; not needed, since χ came from scqubits) |
| scikit-fem / gmsh | 12.0.2 / 5.0.0 | gmsh import failed with `OSError: libGLU.so.1: cannot open shared object file`; fixed by `apt-get install libglu1-mesa libxcursor1 libxinerama1 libxft2` |
| SQuADDS | 0.5.5 | OK (pip 5 min 28 s, the heaviest install). Pulled in quantum-metal 0.10.2, pyEPR-quantum 1.0.2, pyaedt 0.23.0. Pip conflict: `pyaedt 0.23.0 requires pydantic<2.13,>=2.6.4, but you have pydantic 2.13.5` (Ansys-side only; nothing here uses pyaedt) |
| quantum-metal (qiskit_metal) | 0.10.2 | Headless import + `DesignPlanar` + `TransmonCross` rebuild OK (2.8 s); no GUI used |
| palace-solver (Palace wheel) | 0.20.0.post2 | OK (94 MB wheel, 3.7 s). `pip download palace` (the wrong package name) fails with `Failed to build 'palace'` |
| pytest | 9.2.0 | OK |
| numpy / scipy / pydantic / matplotlib | 2.5.5 / 1.18.1 / 2.13.5 / 3.11.2 | OK |

Background on the tools:
- qpdk is gdsfactory's open superconducting PDK, with parametric transmons, CPW resonators and SAX/JAX analytic S-parameter models ([QPDK docs](https://gdsfactory.github.io/quantum-rf-pdk/), [quantum-rf-pdk on GitHub](https://github.com/gdsfactory/quantum-rf-pdk)).
- scqubits' `Transmon` solves the charge-basis Hamiltonian with cutoff `ncut` ([scqubits Transmon docs](https://scqubits.readthedocs.io/en/latest/guide/qubits/transmon.html)), following [Koch et al., PRA 76, 042319](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.76.042319).
- The Palace binary wheel is described as needing "no conda, no docker, no compiler, and no MPI" ([palace-solver on PyPI](https://pypi.org/project/palace-solver/0.19.0/)). The official route is Spack ([Palace on GitHub](https://github.com/awslabs/palace), [Palace Quick Start](https://awslabs.github.io/palace/stable/quick/)).
- SQuADDS is a database of Qiskit-Metal designs simulated by finite elements, some experimentally validated, hosted on Hugging Face ([SQuADDS paper, Quantum 8, 1465](https://quantum-journal.org/papers/q-2024-09-09-1465/), [SQuADDS_DB dataset](https://huggingface.co/datasets/SQuADDS/SQuADDS_DB)).

## Measured numbers

Provenance tags:
- **solved**: numerical inversion with scqubits.
- **fem-lookup**: qpdk's bundled precomputed Palace capacitance tables (parquet), interpolated inside their grid.
- **extrapolated**: linear extrapolation outside that grid.
- **analytic**: closed-form conformal-mapping CPW formulas in qpdk.
- **fem-local**: my own 2-D gmsh + scikit-fem cross-section solve.
- **circuit**: qpdk SAX linear S-parameter model.
- **hamiltonian**: scqubits HilbertSpace diagonalisation.
- **db-lookup**: SQuADDS records (Ansys-simulated by the SQuADDS authors, not by me).
- **palace-run**: Palace binary executed here.

### Step 1: scqubits target solve (solved)

| Quantity | Value |
|---|---|
| EJ | 15.3476 GHz |
| EC | 0.22311 GHz |
| EJ/EC | 68.79 |
| Required CΣ | 86.82 fF |
| Required LJ | 10.651 nH |
| Achieved f01 / α | 5.000000 GHz / −250.000 MHz |
| Error | f01 4×10⁻⁹ kHz, α 0 kHz (ncut = 31) |

### Step 3: extracted / estimated parameters

| Quantity | Value | Provenance |
|---|---|---|
| Coupon caps, 394 µm plate: c_ag, c_bg, c_ab, c_ar, c_br | 62.14, 72.79, 50.19, 26.21, 2.10 fF | fem-lookup |
| Coupon c_ar at 300 µm plate | 22.02 fF | fem-lookup |
| Pad-only `double_pad_transmon` C, 250×400 µm, gap 20 µm | 84.99 fF | fem-lookup |
| CPW ε_eff / Z0 (t = 0.2 µm) | 6.0652 / 49.31 Ω | analytic |
| CPW ε_eff, zero thickness | 6.22456 | analytic |
| CPW ε_eff / Z0, local FEM (7,266 nodes, 0.74 s) | 6.22450 / 50.73 Ω | fem-local |
| Mesh refinement: lc 0.1 → 0.05 µm, 3 mm domain (31.6k → 41.7k nodes) | ε_eff 6.22470 → 6.22471; Z0 50.84 → 50.87 Ω | fem-local |
| f_r shift if zero-thickness ε_eff were used instead of the thickness-corrected one | −90 MHz | analytic vs analytic |
| Palace spheres example, 2 MPI ranks | C11 = 1.2374 pF, C12 = −0.4771 pF, C22 = 2.4784 pF; 10.7 s, 0.8 GB peak | palace-run (smoke test, not our geometry) |

Local FEM agrees with the zero-thickness analytic ε_eff to 0.001% and is mesh-converged to about 0.004%. Z0 moves about 0.3% with refinement because of the edge singularity. The 2.7% gap to the thickness-corrected analytic value is a modelling difference (zero-thickness conductors versus 0.2 µm), not a solver error.

### Steps 4–5: designs, Hamiltonian, check

| | Intent | Nominal design (plate 394 µm, in FEM grid) | Tuned design (plate 55.45 µm, extrapolated) |
|---|---|---|---|
| Resonator length / LJ | – | 4165.3 µm / 10.197 nH | 4224.4 µm / 10.363 nH |
| CΣ (required 86.82 fF) | – | 90.40 fF | 89.35 fF |
| Dressed f01 | 5.000 GHz | 4.9998 (−0.20 MHz) | 5.0000 (−0.008 MHz) |
| α | −250 MHz | −233.9 (+16.1 MHz) | −241.0 (+9.0 MHz) |
| Dressed f_r | 7.000 GHz | 7.0002 (+0.18 MHz) | 7.0000 (+0.01 MHz) |
| g | 80 MHz | 179.8 MHz (+125%) FAIL | 80.02 MHz PASS |
| χ, full diagonalisation / perturbative (qpdk) | – | −4.48 / −3.66 MHz | −0.90 / −0.72 MHz |
| f_r, lumped vs distributed circuit | – | 7.084 vs 6.987 GHz (bare+load) | 7.094 vs 6.998 GHz |
| S21 dips with LJ as a linear inductor (circuit) | – | 5.2199 GHz, 7.00285 GHz (−34.6 dB) | Not valid (the circuit model has the 394 µm coupler hard-wired) |
| `check` result | – | pass = False | pass = True, certified = False |

How to read the table:
- On the nominal design, the independent SAX S21 dip (7.00285 GHz) agrees with the Hamiltonian dressed f_r (7.0002 GHz) to 2.7 MHz.
- The linear qubit-mode dip at 5.22 GHz is consistent with √(8EJEC) ≈ 5.24 GHz. That linear mode is not the anharmonic f01.
- The lumped LC resonator estimate is about 97 MHz off the distributed CPW model. The distributed model is needed.
- On the tuned design, the residual α error comes from CΣ being 2.5 fF above the required value. Shrinking the pads slightly would close it. That knob is not automated.

### SQuADDS database lookup (db-lookup)

I asked for TransmonCross + quarter-wave `RouteMeander`, target {5.0 GHz, −250 MHz, 7.0 GHz, 80 MHz, κ 120 kHz}. That system has 22,196 combined rows; the lookup took 5.7 s, including the Hugging Face download.

The closest Euclidean match:
- f01 5.032 GHz, α −253.6 MHz, g 76.8 MHz.
- Cavity 6.664 GHz (336 MHz off target), κ 129 kHz.
- cross_length 170 µm, resonator total_length 3900 µm.
- Tagged `simulator_qubit: Ansys HFSS`, group LFL, created 2023-09-20.

Its EJ (15.3476 GHz) equals my scqubits solve, which suggests SQuADDS also sets EJ from the target. This is a useful independent starting point for a second geometry family. It does not certify the qpdk design.

### Wall times (s, single run)

| Step | Time |
|---|---|
| scqubits target solve | 1.22 |
| FEM-table lookup (first load of parquet) | 4.05 |
| CPW analytic | 0.51 |
| Local 2-D FEM (default mesh) | 0.77 |
| Nominal design solve (includes SAX JIT warm-up) | 8.20 |
| Tuned design solve | 1.52 |
| Hamiltonian + check | 0.006 |
| Layout GDS + PNG | 2.12 |
| SAX S21 sweep | 2.19 |
| Full pytest suite | 17.0 |
| Palace spheres smoke test | 10.7 |

## Layout

- GDS: `spikes/phys/out/transmon_readout.gds`
- PNG: `spikes/phys/out/transmon_readout.png`

The cell is 1411 × 1694 µm. I inspected the PNG. It shows the double-pad transmon in its ground cut-out, the 55 µm coupling plate below it, the CPW lead, the meandered λ/4 resonator, and a probe-line segment. There are no visible overlaps. The cell is `transmon_with_resonator_and_probeline` with `resonator_open_end=False`.

## Closing the loop

`check(intent, design)` is in `phys_spike/chain.py`. `tests/test_chain.py` produced real output: `7 passed, 2 warnings in 17.00s`. The tests:
1. The scqubits solve hits 5.0 GHz / −250 MHz.
2. The tuned design passes `check` with `certified=False` and provenance `extrapolated`.
3. The nominal design fails, on g only.
4. Negative control: resonator length ×0.9 must fail.
5. Negative control: LJ ×1.2 must fail.
6. The GDS is written and larger than 500 µm on each side.
7. Local FEM ε_eff is within 0.1% of the zero-thickness analytic value.

## What was hard

1. qpdk's default `resonator_open_end=True` shows no λ/4 dip near 7 GHz in the circuit model. A shorted end (`False`) was needed. That is easy to get wrong silently.
2. The intent g = 80 MHz is far below what qpdk's stock coupon gives (180 MHz). Hitting it needs a plate 5–7× smaller than the smallest FEM-tabulated one. That is exactly where table-driven extraction stops being trustworthy.
3. The three knobs interact. LJ, resonator length and plate length all move CΣ, f_r loading and g, so the solver needed iterative passes.
4. Dependency weight: SQuADDS took 5.5 min and pulls in Ansys-oriented pyaedt with a pydantic conflict. gmsh needed system GL libraries.

## Laptop-class CPU limits

- Everything in the table ran in seconds on CPU.
- What was not done here is a 3-D Palace electrostatic or eigenmode run on the actual GDS. That needs GDS→3-D mesh (gmsh) plus a Palace config. Palace's own docs say its typical use is parallel large-scale 3-D FEM ([Palace on GitHub](https://github.com/awslabs/palace)).
- The spheres example already peaked at 0.8 GB on a tiny mesh. A full transmon + meander eigenmode run is likely a workstation or cluster job. A capacitance-only coupon run is plausibly laptop-feasible. That is not measured.
- qpdk has a Colab notebook driving Palace through `gsim` ([qpdk Palace wirebond notebook](https://colab.research.google.com/github/gdsfactory/quantum-rf-pdk/blob/main/notebooks/palace_wirebond_bridge.ipynb)), which suggests a ready path. I did not run it.

## Ranked recommendation

1. Adopt qpdk + gdsfactory + scqubits as the default chain. It installs cleanly on Python 3.14 and covers layout, analytic and circuit models, and Hamiltonians in one environment.
2. Next spike: run a Palace electrostatic simulation, using the pip wheel, on the 55 µm-plate coupon to turn `certified=False` into a real FEM number. Also extend the capacitance table down to about 50 µm.
3. Keep the `certified` flag and provenance tags as first-class outputs. Pass on extrapolated data must never be reported as verified.
4. Use SQuADDS as a cross-family sanity check (TransmonCross), not as the primary path. It is heavy and tied to the Ansys ecosystem.

Defer:
- 3-D eigenmode/EPR for χ and κ.
- Flux-tunable devices.
- Junction capacitance and fabrication tolerance sweeps.
- quantum-metal-based layout. Its headless import works, but it duplicates qpdk.

## Top 3 risks

1. Extrapolated capacitances. The only all-pass design sits at 55 µm, well outside the 300–394 µm FEM grid. g, and so χ, could be off by tens of percent.
2. Thickness and model sensitivity. The choice of CPW thickness model alone shifts f_r by about 90 MHz, and the lumped vs distributed model shifts it by about 97 MHz. Either exceeds the ±20 MHz tolerance, so the model choice must be pinned.
3. Toolchain churn. qpdk was at 0.4.4 in this run, and the docs and PyPI show frequent releases ([qpdk 0.4.2 on PyPI](https://pypi.org/project/qpdk/0.4.2/)). Defaults such as `resonator_open_end` and the dataset grids can change under us. Pin versions.

## Unverified / open questions

- Not verified: the capacitances of the tuned 55 µm-plate design. They are extrapolated, with no FEM run.
- Not verified: Palace on our own geometry. Only the shipped spheres example was run, and its C values were not compared against an analytic result.
- Not verified: the χ values. They come from a lumped Hamiltonian with qpdk-derived g. No 3-D EPR or eigenmode run was done. Full and perturbative χ differ by about 20%.
- Not verified: the SQuADDS record's simulator labels and validation status, which I took as stored. Its 336 MHz cavity mismatch means it is not a solution to this intent.
- Not verified: κ, T1, junction capacitance and fabrication variation. None were modelled.
- Open: does qpdk's `double_pad_transmon` FEM table use the same 15 µm gap as the layout? I used 20 µm for the pad-only lookup because of the grid values. The coupon table drives the design, but the consistency was not confirmed.
- Open: the gsim-based Palace path from qpdk notebooks was not attempted.

## Small source files (copy these; exclude `.venv/`, `out/`, `palace_smoke/`)

- `spike_phys/phys_spike/__init__.py`
- `spike_phys/phys_spike/chain.py` (278 lines)
- `spike_phys/phys_spike/cpw_fem.py` (119 lines)
- `spike_phys/run_chain.py` (29 lines), which writes `out/report.json`, the GDS and the PNG
- `spike_phys/extras.py`, which runs FEM convergence, the quantum-metal headless check and the SQuADDS lookup, and writes `out/extras.json`
- `spike_phys/tests/test_chain.py` (64 lines)
