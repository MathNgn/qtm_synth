# Sherlock session: qtm_synth founding plan

Date: 2026-12-24. Topic: architecture and 10-loop build plan for an English-to-quantum-design tool set.

Outcome: plan written to `docs/QTM_SYNTH_SHERLOCK_PLAN.md`. Ten research notes in `research/`. Two test builds in `spikes/`.

| Step | Result |
|---|---|
| 1 Reflect | Seven failure candidates: spec gap, silent model errors, no single spine, scale, verification limits, upstream churn and licenses, commoditization |
| 2 Distill | Three: correctness of model output; one representation cannot span six levels; reason to exist |
| 3 Investigate | Ten research slices; GHZ/Grover and Shor test builds run and re-run |
| 4 Analysis | Six-level architecture, verification ladder, risk register |
| 5 Suggestions | Ten loops with pass/fail exit tests |
| 6 Cleanup | Nothing temporary left; test builds kept as the seed of Loop 1 |

Defect found during the session: MQT QCEC 3.12.1 with default parallel checkers intermittently returns `no_information` (11 of 30 test processes on one Grover lowering; once on a Shor N=15 lowering). `parallel=False` or `run_zx_checker=False` removed it in 30 of 30. Root cause not found. Pattern: silent fallback masking errors. Reproducer: `spikes/ghz_grover/test_qcec_flake.py`.

Second limit found: whole-circuit QCEC gave no verdict for Shor N=21 (15 to 24 qubits, 10k to 36k two-qubit gates) within 120 to 240 s.

## Follow-up, 2026-12-25 (plan v2)

Trigger: the founding questions were settled (mathngn.org as home; the name `qtm_synth`; superconducting first if a fresh survey supports it) and the vision was stated: LLM-based design of quantum hardware, abstract or physical, with blogs, seminars, papers and tutorials alongside the code.

| Slice | Result |
|---|---|
| Hardware-type survey (`research/10`) | Superconducting first for chip-level design; neutral atoms second as the real-hardware path; photonics later |
| LLM hardware design (`research/11`) | Proposer plus deterministic evaluator everywhere; open certified chain and a public physical-design benchmark are unclaimed |
| Education and publishing (`research/12`) | Per-loop blog, notebook, talk, paper; Quarto site; IEEE Quantum Week 2027 deadlines; JOSS six-month rule |
| Physical test build (`research/13`, `spikes/phys/`) | Specification to GDS to Hamiltonian to check runs on CPU; 7 tests pass on re-run; the design that meets the specification is pass but not certified (extrapolated capacitances) |

Second defect pattern found: the physical check shares its forward model with the designer, so a pass is a round trip, not an independent verdict. Same family as the QCEC `no_information` finding: a check that cannot disagree is not a check. Plan v2 requires sign-off by a different path.
