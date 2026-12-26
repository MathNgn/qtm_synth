# Sherlock session: qtm_synth v0.1 build, five loops

Dates: 2026-12-25 to 2026-12-26. Goal: three or more designs certified end to end from English, a command-line tool that writes circuits and diagrams, an agent interface, benchmark scripts, and optimization that includes cube covers.

Each loop follows the same six steps: reflect on what could be wrong, distill to the few causes that matter, investigate with instrumented runs, analyse with evidence, suggest, clean up. Numbers are from commands recorded in `bench/results/` and in the tests. A number marked (helper) was measured by a helper agent and not rerun by the lead.

## Loop 1. Walking skeleton: is a certificate after every stage practical?

| Step | Result |
|---|---|
| Reflect | Five ways the skeleton could mislead: the checker says yes too easily; wire permutations from routing make "equivalent" ambiguous; an optimizer pass is trusted because it usually works; a certificate that cannot be re-run; diagrams that do not match the circuit that was checked |
| Distill | Two that matter: what exactly is compared at each stage, and what counts as a pass |
| Investigate | 128 random circuits on 4 targets and 4 levels, each compared a second time by full matrices; one stage corrupted on purpose, down to a 1e-3 rad rotation |
| Analysis | See table below |
| Suggestions | Keep the verdict rule strict; record the wire map in every stage record; re-check from files on disk |
| Cleanup | No temporary code left; the corruption hook stays as `_tamper`, used by `qtm-synth selftest` |

| Evidence | Where |
|---|---|
| Only `equivalent` and `equivalent_up_to_global_phase` pass | `src/qtm_synth/verify.py:20` |
| Sequential checker configuration, alternating and simulation checkers | `src/qtm_synth/verify.py:24` |
| Stage inputs and outputs compared after undoing the routing permutation | `src/qtm_synth/lower.py:124`, `:141` |
| 128 of 128 random lowerings certified and confirmed by matrices | `tests/test_core.py:38` |
| Corrupted stage rejected, including 1e-3 rad | `tests/test_core.py:54`, `:69` |
| A run can be re-checked from its folder | `src/qtm_synth/pipeline.py:224` |

Finding carried forward: Qiskit's `transpile` assumes by default that qubits start in zero, and its synthesis then borrows an idle wire as a clean ancilla. The output is not equivalent as a unitary. The checker rejected it. Every transpile call now passes `qubits_initially_zero=False` (`src/qtm_synth/lower.py:44`), with a regression test (`tests/test_core.py:174`).

## Loop 2. Three designs and Shor: where does whole-circuit checking stop?

| Step | Result |
|---|---|
| Reflect | A design can pass its own reference check and be wrong; the checker can run out of time; Shor for 15 can be "compiled" until nothing is left of the algorithm |
| Distill | (1) Reference checks that compare distributions miss faults that only change phases. (2) The checker has a size limit well below the designs we want |
| Investigate | 25 mutants each for QPE and QAOA; single gate drops in Shor; whole-circuit checks on Shor with a general adder-based multiplier; block granularity measured |
| Analysis | See tables below |
| Suggestions | Compare full output states, not distributions; certify long circuits block by block and say in the certificate what that does and does not establish |
| Cleanup | Auto mode threshold lowered from 600 to 200 logical gates after a 540-gate circuit failed whole (`src/qtm_synth/pipeline.py:23`) |

| Design | Mutants caught before | After full-state check | Survivor |
|---|---|---|---|
| QPE (helper) | 12 of 15 | 24 of 25 | Trailing Z on a counting qubit with a dyadic phase: a global phase on a basis state |
| QAOA (helper) | 14 of 15 | 25 of 25 | None |
| Shor order finding (helper) | 0 of 28 controlled-phase drops seen by the distribution check | 1 of 28 seen; the other 27 are true no-ops on this input | Multiplier blocks are checked on their own for every x < N |

| Shor case | Two-qubit gates | Whole-circuit check | Block by block |
|---|---:|---|---|
| N=15, permutation multipliers | 438 (heavy-hex) | Certified, about 2.4 s | Not needed |
| N=15, adder-based | 2856 after synthesis | `probably_equivalent` after 160 s: rejected | One block per multiplier: rejected at 120 s. 28 finer blocks: certified, 112 checks, 11 to 22 s |
| N=21, permutation | 7828 after synthesis | `probably_equivalent` at 120 s: rejected (helper) | 12 blocks, 48 checks, certified, 21 to 46 s |
| N=21, adder-based (helper) | 27632 (line) | Not attempted | 77 blocks, 308 checks, certified, 160 s |

The composition step is the one thing the checker does not see. It is written into the certificate (`src/qtm_synth/certificate.py`, mode `blocks`), and the whole logical and lowered circuits are simulated on five inputs as a guard on the bookkeeping (`src/qtm_synth/lower.py:353`).

## Loop 3. Optimization: do cube covers help?

| Step | Result |
|---|---|
| Reflect | The cube-cover minimizer could be wrong; a minimum cover could be the wrong objective; a weak baseline could flatter the result |
| Distill | (1) Trust in the minimizer. (2) Sum-of-products against exclusive-or for phase oracles |
| Investigate | 55 Boolean functions on 3 to 6 variables, 7 oracle constructions each, 4 checks per construction; minimizer output compared with an independent exact solver; lead reproduction on 118 random functions |
| Analysis | See table below |
| Suggestions | Keep the minimizer behind an independent check; treat exclusive-or covers as the objective; report against Qiskit's diagonal synthesis, not only against minterms |
| Cleanup | `qtm-synth oracle` command wired to the study code (`src/qtm_synth/cli.py`), with a test |

| Question | Answer |
|---|---|
| Is every construction correct? | 55 of 55 functions, every variant, all applicable checks: four for cube-based forms, two for diagonal synthesis, which has no cube list (helper) |
| Which is cheapest? | Diagonal synthesis on 35; Reed-Muller forms on 12; disjoint minimized cover on 4; minterms on 3; inclusion-exclusion on 1 (helper) |
| Is the minimized disjoint cover ever worse than minterms? | No, 0 of 55 (helper) |
| Where do cube methods win? | Structured functions: parity (2560 to 0 two-qubit gates at n=6), subcubes, comparators aligned to powers of two, low-degree polynomials |
| Is the minimizer right? | Not always. Lead run: 2 wrong covers and 4 false optimality certificates in 118 random cases with TopoSpine 0.2.0 `espresso_horn_minimize`. Reproducer: ON 000, 001, 011, 111 with don't-care 110 returns a cover that misses 000 |
| What does the tool do about it? | Re-verifies every cover and falls back to its own exact solver (`src/qtm_synth/optimize/cubecover.py:103`, `:334`) |

Outside-the-box result: the checker cannot tell a phase oracle for f from one for NOT f, because they differ by a global phase. For a phase oracle used under control this matters, so the oracle code adds a phase-exact unitary comparison.

## Loop 4. Adversarial review by a fresh reviewer

A fresh agent on a different model, who wrote none of the code, was asked to break the tool: certify a wrong circuit, get a wrong answer reported as right, get a wrong parse without a question, crash it.

| Step | Result |
|---|---|
| Reflect | Five ways my own tests could flatter the tool: faults I chose are the faults I catch; the re-check trusts the folder it re-checks; "certified" is read as "right answer"; the English requests were written by the author of the rules; the wording of the README promises more than the code does |
| Distill | Three that matter: what a certificate covers, what the re-check rebuilds for itself, and how the parser behaves on requests nobody on the build side has seen |
| Investigate | 200 fault-injection runs (5 designs, 2 targets, 2 stages, 10 faults); 8 kinds of edit to a finished run folder; wrong designs fed to the reference checks; 40 fresh English requests, then 40 more from a third agent on another model |
| Analysis | 25 findings: 4 of severity 1, 9 of severity 2, 7 of severity 3, 5 of severity 4. See table below |
| Suggestions | Checksum every file, rebuild from the intent in the re-check, make "ok" require the answer, state the tolerance, turn half-understood requests into questions |
| Cleanup | The reviewer's scripts are kept outside the package; the forgery cases became tests |

| Evidence | Result | Where |
|---|---|---|
| Fault injection | 160 of 200 rejected. The 40 that passed are a global phase (20, the same circuit) and an RZ of 1e-9 (20, below tolerance) | review report, mutation table |
| Tolerance floor | RZ(3e-8) rejected, RZ(2e-8) certified; set by the checker's 1e-8 thresholds | `src/qtm_synth/certificate.py:21` |
| The file a user would run was not covered by a checksum; an X added to it passed the re-check | Fixed: every emitted file is recorded and re-checked | `src/qtm_synth/pipeline.py:299` |
| A consistent forgery (same wrong gate in every stage, checksums recomputed) passed the re-check | Fixed: the re-check rebuilds the circuit from the intent and repeats every check; 16 forgeries rejected | `src/qtm_synth/pipeline.py:252`, `tests/test_core.py:337`, `:344` |
| Shor N = 15 with base 14 certified, 0 of 2000 shots gave a factor, agent interface said ok | Fixed: ok requires certificate and answer | `src/qtm_synth/pipeline.py:141`, `tests/test_robustness.py:184` |
| Reference checks look at one input: a QPE with a trailing Z, a GHZ with a leading controlled gate, a Grover with a negated oracle, 15 of 22 single-gate drops in Shor N = 15 all pass | Not fixed. Stated in the README and in the certificate text | `README.md`, "What a certificate does not tell you" |
| English, fresh requests, blind: silent wrong builds in 6 of 40 (reviewer's set), then 2 of 40 (third set, after fixes for the first two) | Guards added; now 0 and 1. Cost: 10 unneeded questions in the third set | `docs/ENGLISH_FRONT_END.md`, `src/qtm_synth/nl.py:456`, `tests/test_nl.py:199`, `:215` |
| Crashes and unbounded work in the agent interface | Type checks, positive timeout, one-line errors, size limits | `src/qtm_synth/mcp_server.py:13`, `tests/test_robustness.py` |

What I take from this loop. The certificate says less than I had been saying. It says the lowered circuit equals the logical circuit, to a tolerance of 1e-8. Whether the logical circuit is the right design rests on a reference check that looks at one input, and the answer check is a separate thing again. And my fault-injection tests had all passed because I had chosen the faults.

Not done by the reviewer: an error confined to a small subspace of a wide circuit (the checker's distance is normalized by dimension, so this could hide above the floor); fault injection in block mode for the scalable Shor arithmetic beyond one dropped gate; faults in the optimization and ZX stages; a live model behind the English front end; a rerun of the benchmark.

## Loop 5. Fact-check of the write-ups, and what to try next

Four write-ups came out of this build: a blog post, a tutorial, a seminar deck and a paper draft. Each was written by an agent. Two fresh agents, on models different from the ones that wrote the text, compared every number and every claim about behaviour with the measured results file and with the review report. They were told to report problems only and to edit nothing.

| Step | Result |
|---|---|
| Reflect | Five ways a write-up drifts from the measurements: a number copied wrongly; a number that exists nowhere; a word stronger than the evidence ("every", "deterministic", "exact"); a statement true of one mode and written as if true of all; a number made stale by a later fix |
| Distill | Wording stronger than the evidence is the common one, and the README is where it matters most |
| Investigate | 316 claim-bearing lines in the blog, seminar, tutorial and README; 145 claims in the paper and its reference list |
| Analysis | See table below |
| Suggestions | Keep a results file as the only source of numbers; fact-check with a different model from the writer; write the limits next to the claim, not in a later section |
| Cleanup | All flagged items corrected; tutorial rebuilt; tests rerun |

| Evidence | Result |
|---|---|
| Blog, seminar, tutorial, README | 29 rows flagged. One wrong attribution of a number (15 of 22 single-gate deletions is 14 of 16 in the first multiplier plus 1 of 6 in the second). The rest were wording: "deterministic" for seeded code; "after every stage and end to end" for block mode, where the whole follows by composition; "repeats every check" for a re-check that reads the recorded answer; a tolerance measured on two small circuits stated generally; goals in the README written in the present tense |
| Paper | 7 rows flagged. One wrong width, in text I wrote myself: the adder-based order-finding circuit has 2n+2 qubits plus the counting register (14 for N = 15, 17 for N = 21), not 2n+3 plus the counting register. Two works named without a reference entry. Four numbers not in the results file; all four were found in the repository's result files |
| After the fixes | 330 tests pass; the design matrix is again 116 of 116 with identical gate counts; self-test 5 of 5 |

Where I would look next, outside the plan as written:

1. Strengthen the reference check, since that is where a wrong design gets in. For small widths compare the full unitary, or the action on every basis state, with a specification written independently of the builder. The review's four counterexamples are ready-made tests.
2. Test the tolerance on wide circuits. Put a large rotation on a small controlled subspace of a 12-qubit circuit and see whether the checker's normalized distance lets it through.
3. Fault injection inside block mode and inside the optimization stages, which the review did not reach.
4. A fresh blind set of English requests for every release, written by someone who has not seen the rules, with the blind score published next to the fixed one.
5. Run the English front end with a live model, and count how often the typed-intent boundary and the unused-number guard stop a wrong parse.
6. Use the same machinery on the measuring side of post-quantum cryptography: check a published elliptic-curve point-addition circuit on every input at toy width, and recount its gates under one stated convention. See `research/14_post_quantum_bitcoin_tie_in.md`. This is auditing of resource estimates, not an attack.
7. Report the cube-cover minimizer's wrong covers upstream with the two reproducers in the results, and re-run the oracle study once it is fixed.
