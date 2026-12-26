# 14 — Post-quantum Bitcoin: where a certificate-carrying tool can help

Status: research note plus a small feasibility probe (25 Dec 2026). Scope is defensive: measuring and checking the circuits that published cost estimates rest on. Nothing here is, or should be described as, an attack capability.

## 1. The secp256k1 estimates, and who checked what

The timeline debate rests on a short list of papers. They count different things, so I report each one's own claim.

- Google Quantum AI and co-authors state that Shor's algorithm on secp256k1 can run with at most 1200 logical qubits and 90 million Toffoli gates, or at most 1450 qubits and 70 million Toffoli gates. They did not publish the circuits. They "use a zero-knowledge proof to validate these results", and version 2 "patches software bug enabling exploit against ZKP soundness" ([Babbush et al., ePrint 2026/625](https://eprint.iacr.org/2026/625)).
- Schrottenloher then published an open design with about 1.5% more qubits and 6.5–10% fewer Toffoli gates than Google's figures. It is implemented in the Qarton library and tested on random inputs, with failure probability at most \(2^{-13.3}\) on 10,000 inputs ([arXiv:2606.02235](https://arxiv.org/html/2606.02235)).
- The IonQ team optimized Schrottenloher's circuits to about 1450 qubits and \(40\cdot10^6\) Toffoli gates. They estimate 25.7 days on 19,397 physical trapped-ion qubits, with 63% success ([arXiv:2609.05625](https://arxiv.org/abs/2609.05625)). Their correctness evidence is statistical: a Clopper–Pearson bound from simulation, giving failure at most 0.000149304 for the in-place multiplier with confidence \(1-2^{-129}\). They also ran component simulations of the compiled schedule, including the 256-bit approximate modular adder on basis inputs and phase-aware runs "at reduced scale" ([HTML version](https://arxiv.org/html/2609.05625)). I found no circuit-code release in the paper text.
- Luo et al. report 835 logical qubits at \(2^{30.88}\) Toffoli gates. That is far fewer qubits but many more gates than the Google operating points. Their counts come from transpiling Qiskit circuits to {CCX, CX, X}. Test suites cover primes from \(p=3\) to 512 bits, and the code is on GitHub ([arXiv:2607.13816v2](https://arxiv.org/html/2607.13816v2)).
- Chevignard, Fouque and Schrottenloher trade gates for space. Their abstract gives 1193 qubits and 22 runs of \(2^{38.98}\) Toffoli gates each ([ePrint 2026/280](https://eprint.iacr.org/2026/280)). I read only the abstract.
- Khattar et al. do not propose a new circuit. They split Shor into pre-key and post-key phases and spread the work over 13 quantum-networked or 37 classically networked machines, which brings key recovery to about 21 seconds. On their model, the success rate of Bitcoin on-spend attacks rises from about 61% to about 96% ([arXiv:2612.13694](https://arxiv.org/html/2612.13694)).
- ECDSA.Fail is a public leaderboard for one secp256k1 point addition, scored as \(Q\times T\). At the paper's cutoff the best entry had \(Q=1{,}151\) and \(T=1{,}299{,}453\) ([arXiv:2609.09582v2](https://arxiv.org/pdf/2609.09582v2)). StarkWare's tracker lists the 17 Dec 2026 record as 1,223 qubits and 715,176 Toffoli gates. It also places Google at "up to 1,425 / up to 2.1M" per addition ([StarkWare Quantum Hub](https://quantum.starkware.co/research/ecdsa-resource-estimates)).

Disagreements and caveats:

1. Luo et al. cite the Chevignard et al. space-optimized point as 1098 qubits and \(2^{38.10}\) Toffoli gates ([arXiv:2607.13816v2](https://arxiv.org/html/2607.13816v2)). That does not match the revised abstract's 1193 qubits and \(2^{38.98}\), and the ePrint page itself notes typo corrections ([ePrint 2026/280](https://eprint.iacr.org/2026/280)).
2. The ECDSA.Fail authors say their own comparison with Google and Schrottenloher is not "formal dominance", because "differing interfaces and accounting conventions" apply. In particular, the benchmark supplies one addend classically, and \(T\) is an average executed count rather than a static one ([arXiv:2609.09582v2](https://arxiv.org/pdf/2609.09582v2)).
3. ECDSA.Fail's evaluator checks the classical output, clean ancillas and leftover phases on 9,024 test points derived from a SHAKE256 hash of the circuit. The paper itself shows two weaknesses. Submitters can search a 48-bit nonce for a favourable test set, and approximate circuits "validated only over the selected support" do not establish all-input correctness. The archive also contains a `DUMMY_TOFFOLIS` padding mechanism ([arXiv:2609.09582v2](https://arxiv.org/pdf/2609.09582v2)).

In short, no published secp256k1 circuit has an all-input correctness proof. The best evidence available is sampled simulation, which works because these "kickmix" circuits can be simulated classically on basis inputs.

## 2. The hash side

NIST defines its security categories by reference primitives. Category 1 must cost at least as much as key search on AES-128, and Category 2 at least as much as collision search on SHA-256. NIST suggests limiting attack depth with a MAXDEPTH between \(2^{40}\) and \(2^{96}\) logical gates ([NIST PQC security criteria](https://csrc.nist.gov/projects/post-quantum-cryptography/post-quantum-cryptography-standardization/evaluation-criteria/security-(evaluation-criteria))).

The Bitcoin designs lean on these definitions:

- SHRINCS (BIP 363) targets "NIST security category 1: 128 bits of classical and 64 bits of quantum security" with SHA-256 ([SHRINCS BIP](https://raw.githubusercontent.com/SHRINCS/shrincs-bip/main/SHRINCS.md)).
- Blockstream's parameter work trades the signing budget against signature size: about 7,872 bytes for SLH-DSA and 5,792 bytes at a \(2^{40}\) budget ([Blockstream](https://blog.blockstream.com/op_checkshrincs-a-hash-based-signature-opcode-for-post-quantum-bitcoin)).
- BIP 360's P2MR claims 128-bit collision and 256-bit preimage resistance from its 256-bit hash ([BIP 360](https://bitcoin.org/bip/360/)).

Circuit cost matters here because "64 bits of quantum security" is a query count. Amy et al. built a SHA-256 Grover preimage circuit about \(2^{153.8}\) surface-code cycles deep on about \(2^{12.6}\) logical qubits, or \(2^{166.4}\) logical-qubit-cycles in total. They put this at up to "275 billion times more expensive" than the query count suggests ([Amy et al.](https://link.springer.com/chapter/10.1007/978-3-319-69453-5_18)). A 2026 survey finds that published SHA-256 circuit estimates cannot be compared directly, because they differ in scope, metrics and optimization assumptions ([Vickers-Hayes et al.](https://arxiv.org/html/2612.06234v1)). Dallaire-Demers' mining study gives a per-round Boolean ledger of 1 Toffoli per bit for Ch and 2 for Maj, or 96 per round ([arXiv:2603.25519](https://arxiv.org/html/2603.25519)).

None of this threatens 128-bit hash parameters. But the safety margin is argued from gate ledgers that nobody has machine-checked, and that is a gap we can fill.

## 3. What we could contribute, ranked

Value means value to the Bitcoin post-quantum effort. Effort means effort for us.

| Rank | Contribution | Value | Effort |
|---|---|---|---|
| 1 | Toy-width, all-input checks of a public point-addition circuit (ECDSA.Fail repo or Schrottenloher's Qarton code), with independent re-counts of Toffoli gates and peak width. This closes the "validated only over the selected support" gap at small sizes. | High | Medium, depending on whether their generators accept a small prime (unknown) |
| 2 | A counting-convention normalizer: one table that maps static Toffoli, average executed Toffoli, AND-with-measurement and CSWAP accounting onto a common basis for the papers in §1. | Medium-high | Low |
| 3 | A certified arithmetic block library at small widths (modular add, multiply, inversion, toy-curve point addition), with exact counts checked against symbolic formulas such as Qualtran's | Medium-high | Medium |
| 4 | Certified reversible SHA-256 pieces (Ch, Maj, \(\Sigma\) functions, 32-bit adder, then one round) with exact Toffoli counts, feeding the hash-side ledgers | Medium | Low to medium (started, §6) |
| 5 | A toy-curve discrete-log teaching design in the qtm_synth registry | Low-medium | Medium |

Out of reach: whole 256-bit circuits cannot be equivalence-checked in one piece.

- Our N=21 Shor spike was inconclusive under MQT QCEC at 120–240 s with 12k–36k CX gates (research/09b_shor_demo.md).
- The lead also reports a 14-qubit modular-exponentiation circuit of about 2900 two-qubit gates that could not be checked whole in two minutes. That figure is from the lead's run; I did not re-run it.

So we certify block by block. For pure X/CX/CCX circuits, an exhaustive basis-state check is a full proof, because such circuits add no phases. Circuits with measurement-based uncomputation also need a phase check.

## 4. Risks and etiquette

- Stay on the measuring side. Publish counts, checks and discrepancies, never "time to break Bitcoin" claims.
- Do not present toy-width checks as evidence about 256-bit feasibility.
- Do not join leaderboard optimization races. Lowering the cost of the attack circuit is not our role.
- Report problems in others' circuits privately to their authors first. Treat Google's withheld circuit as withheld.
- Avoid alarmist framing. The ECDSA.Fail authors themselves say their work "does not constitute an executable attack or a complete fault-tolerant resource estimate" ([arXiv:2609.09582](https://arxiv.org/html/2609.09582)).

## 5. Next steps

1. Normalizer table for §1 (rank 2): about 1 day, desk work only.
2. Clone the ECDSA.Fail repo and test whether its generator accepts a toy prime. If it does, check every input at about 8 bits (rank 1): 2–4 days, if the machine allows.
3. Toy-width modular add and multiply blocks with QCEC certificates, compared against Qualtran's formulas (rank 3): about 3 days.
4. Extend §6 to the \(\Sigma\) functions, a certified 32-bit adder at small widths, and one SHA-256 round at reduced word size (rank 4): about 2 days.
5. Send a short note to the SHRINCS and BIP-360 reviewers offering the hash-side ledger: after step 4.

## 6. Feasibility probe (measured)

`examples/ecc_resource_count.py` (output `examples/out/ecc_resource_count.json`) counts Qualtran 0.7.0's `ECAdd`. Its docstring says it follows Litinski 2023 ([arXiv:2306.08585](https://arxiv.org/abs/2306.08585)). Qualtran reports Toffoli-equivalent gates as toffoli + cswap + and_bloq. Results at window size 1:

| Size | Toffoli-equivalent | Qubits |
|---|---|---|
| n=8 (p=127) | 9,892 | 133 |
| n=16 | 36,972 | 253 |
| n=32 | 142,588 | not counted (too slow) |
| n=256 (symbolic) | 8,825,052 | not counted |

At n=256 that is about 4.2 times Google's 2.1M per-addition cap and 12.3 times the current ECDSA.Fail record. That is expected from an older, unoptimized design, and the conventions differ, so read these as rough comparisons. Qualtran requires \(2p-1<2^n\), so a concrete n=256 instance with secp256k1's prime is rejected; the 256 row comes from the symbolic formula, which the script checks against every concrete row.

`examples/sha256_boolean_blocks.py` (output `examples/out/sha256_boolean_blocks.json`) builds Ch and Maj as 4-qubit bit-flip circuits in several forms. Every form passed both a full 16-state permutation check and QCEC against the naive form. An exhaustive search over "affine, then one Toffoli, then affine" circuits found:

- Ch: 1 Toffoli and 3 CNOTs, against 2 Toffolis for the ESOP forms.
- Maj: 1 Toffoli and 5 CNOTs, against 3 Toffolis for the PPRM form and 2 per bit in the ledger in §2.
- Zero Toffolis is impossible for both, since neither function is affine.
- The 3- and 5-CNOT counts are minimal among one-Toffoli circuits over {X, CNOT, Toffoli} without ancillas.

The Maj identity \(x\oplus(x\oplus y)(x\oplus z)\) is elementary, so this is a check, not a new result. Applied to the ledger in §2, it would bring the Boolean part of a round from 96 to 64 Toffoli gates, which is small next to the adders.
