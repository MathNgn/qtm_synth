# 09b — Shor order-finding demo spike (qtm_synth)

Status: done for N=15 (all 7 valid bases, both targets, both opt levels, QCEC-certified, ideal + noisy simulation). N=21 works end to end through Qrisp (factors 3 x 7 recovered on the simulator), but QCEC could not certify it in the time budget. N=35 was not attempted (about 30 qubits; see below).

Code: `spikes/shor/` (`shor_spike/shor.py` 269 lines, `tests/test_shor.py` 64 lines, `run_all.py` 14 lines). Outputs: `spikes/shor/out/` (per-run `metrics_*.json`, `summary.json`, `shor_N*_a*_line_o3.qasm`).

Scope note: this is the standard textbook demo (factoring 15 and 21 on a classical simulator), the same material as the [IBM Quantum Shor tutorial](https://quantum.cloud.ibm.com/docs/en/tutorials/shors-algorithm) and the [Qrisp Shor tutorial](https://qrisp.eu/general/tutorial/Shor.html). It has no cryptanalytic value.

## 1. Environment and versions

Python 3.14.8, fresh venv at `spike_shor/.venv`. The versions below are what `pip install` resolved on 24 Dec 2026 (read with `importlib.metadata`).

| Package | Version | Install result |
|---|---|---|
| qiskit | 2.6.3 | OK |
| qiskit-aer | 0.18.4 | OK |
| mqt.qcec / mqt.core | 3.12.1 / 3.12.0 | OK (no `__version__` attribute; use importlib.metadata) |
| qualtran | 0.7.0 (pulls cirq-core 1.8.0) | OK, imports fine |
| qrisp | 0.8.2 (pulls jax 0.7.1) | OK |
| qiskit-qasm3-import / openqasm3 | 0.6.0 / 1.0.2 | needed for `qiskit.qasm3.loads`; installed separately |
| numpy / pytest | 2.5.5 / 9.2.0 | OK |

I checked locally that `import qiskit.algorithms` fails with `ModuleNotFoundError` in qiskit 2.6.3, so the module builds QPE by hand. The GitHub REST API returned empty bodies from this sandbox, so this file has no license or last-push data; see the open questions.

## 2. What the module does

- `build(intent)`: the intent `{"algorithm":"shor","N":15,"a":7,"level":"logical"}` becomes QPE with \(t=2n\) counting qubits, a work register set to \(|1\rangle\), and controlled \(U_{b}\) with \(b=a^{2^k} \bmod N\). The powers are precomputed classically (the trick used by both the [IBM tutorial](https://quantum.cloud.ibm.com/docs/en/tutorials/shors-algorithm) and [Qrisp](https://qrisp.eu/general/tutorial/Shor.html)), and identity powers are skipped. The last step is an inverse `QFTGate`. There are three backends for \(|x\rangle\to|bx \bmod N\rangle\):
  - `explicit` (N=15 only): textbook SWAP/X networks for b ∈ {2,4,7,8,11,13,14}. Base 14 = −1 is bitwise NOT on 4 bits. This path is exact Clifford+Toffoli.
  - `qrisp` (any N): `QuantumModulus(N)` in-place `*=` inside `with control(...)`, compiled and exported with `.to_qiskit()`. Qrisp implements this with Montgomery reduction ([QuantumModulus docs](https://www.qrisp.de/reference/Quantum%20Types/QuantumModulus.html)). This is the scalable path.
  - `permutation` (any N): a dense \(2^n\times 2^n\) permutation `UnitaryGate`, then `.control(1)`. It is clearly labelled NON-SCALABLE because synthesis is \(O(4^n)\).
- `lower(circ, target, opt)`: `transpile` to basis {cx, rz, sx, x} on `CouplingMap.from_line(nq)` or `from_heavy_hex(d)`, with the smallest odd d that fits (19 qubits for N=15, 57 for N=21), at opt levels 1 and 3, seed 7.
- `verify`: MQT QCEC on `reference(original)` vs the lowered circuit. `reference` is the logical circuit flattened to standard gates at opt level 0. Fixed config: `run_zx_checker=False, parallel=False, timeout=120 s`. Only `equivalent` or `equivalent_up_to_global_phase` counts as a pass. Anything else counts as "not certified".
- `simulate` + `postprocess`: Aer, ideal or with depolarizing noise (p1=1e-3 on sx/x, p2=1e-2 on cx; rz is noiseless because it is virtual). Each shot goes through continued fractions (`Fraction.limit_denominator(N)`) to get r. The shot is a success if \(a^r\equiv1\), r is even and \(a^{r/2}\not\equiv-1\), and then the gcds give the factors.
- `emit`: OpenQASM 3 (`qiskit.qasm3.dumps`) plus metrics JSON (qubits, active qubits, depth, 2-qubit count, T-counts, per-stage wall time).

## 3. Results

### N=15, all valid bases (ideal and noisy runs use line/opt 3, 2048 shots)

The logical columns are for the flattened reference. "2q" is the number of 2-qubit gates. Every QCEC verdict in this table is `equivalent_up_to_global_phase` under the fixed config.

| a | r | logical q / depth / 2q | line o1 depth / 2q | line o3 depth / 2q | heavy-hex o1 depth / 2q | heavy-hex o3 depth / 2q | P(r) ideal | P(factor) ideal | P(factor) noisy | factors |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 4 | 12 / 31 / 32 | 411 / 359 | 351 / 237 | 420 / 305 | 346 / 230 | 0.489 | 0.489 | 0.292 | 3, 5 |
| 4 | 2 | 12 / 23 / 32 | 258 / 233 | 159 / 147 | 248 / 209 | 156 / 147 | 0.488 | 0.488 | 0.333 | 3, 5 |
| 7 | 4 | 12 / 34 / 36 | 419 / 342 | 354 / 230 | 427 / 324 | 351 / 230 | 0.488 | 0.488 | 0.293 | 3, 5 |
| 8 | 4 | 12 / 31 / 32 | 416 / 344 | 376 / 237 | 423 / 323 | 350 / 238 | 0.488 | 0.488 | 0.289 | 3, 5 |
| 11 | 2 | 12 / 27 / 36 | 264 / 239 | 162 / 147 | 271 / 209 | 164 / 150 | 0.518 | 0.518 | 0.314 | 3, 5 |
| 13 | 4 | 12 / 34 / 36 | 438 / 355 | 369 / 231 | 461 / 322 | 350 / 228 | 0.488 | 0.488 | 0.311 | 3, 5 |
| 14 | 2 | 12 / 21 / 36 | 160 / 186 | 96 / 96 | 150 / 159 | 119 / 104 | 0.518 | 0.000 | 0.000 | none (expected) |

- Ideal P(r) is about 0.5, which matches theory: for r=4 the useful phases are 1/4 and 3/4, and for r=2 the useful phase is 1/2. Base 14 = −1 mod 15 can never factor, because \(a^{r/2}=N-1\). The pipeline reports this correctly instead of hiding it.
- Under noise, P(factor) can be a little higher than P(r). The reason is that noisy outcomes give denominators that are multiples of r (for example 12), and those still pass the classical check.
- T-count, N=15: the exact T-count of the arithmetic is 7 × #Toffoli: 105 (15 ccx) for a ∈ {2,7,8,13}, 42 for a ∈ {4,11}, and 0 for a=14. Asking Qiskit to transpile to {cx,h,s,sdg,t,tdg,x,z} also approximates the QFT's arbitrary rotations, which gives about 7,926–8,031 T for the whole circuit. The rotations dominate (about 500 T per rotation at default precision). Which method Qiskit uses (Solovay–Kitaev or gridsynth) and at what ε is not verified.
- QCEC check time per circuit was 0.06–1.05 s. Lowering took 7–34 ms. Ideal simulation took 0.08–0.16 s. Noisy simulation (2048 trajectories) took 8–18 s. Build took 2–5 ms.

Histogram, N=15, a=7, line/opt 3, ideal, 2048 shots (counting register, MSB first):

```
00000000: 530  -> 0      -> r=1 (fail)
10000000: 519  -> 1/2    -> r=2 (fail, 7^2 != 1)
01000000: 516  -> 1/4    -> r=4 -> gcd(7^2±1,15) = (3,5)
11000000: 483  -> 3/4    -> r=4 -> (3,5)
noisy run: same four peaks (316/287/253/245), 178 distinct outcomes total
```

### N=21, a=2 (r=6)

| backend | logical q / depth / 2q | lowered (line) | QCEC | ideal P(r)=P(factor) | factors | wall time |
|---|---|---|---|---|---|---|
| qrisp | 24 / 8,721 / 12,631 (cx 12,626, ccx 150, p 10,293) | o3: depth 29,037, 2q 36,512 | not certified: run did not finish in the budget (see below) | 0.317 (2048 shots) | 3, 7 | build 13.1 s, lower 3.0 s, Aer 779 s* |
| permutation (non-scalable) | 15 / 19,799 / 10,090 | o1: 47,909 / 21,785; o3: 45,101 / 16,527 | o1 and o3 both `no_information` at 120 s timeout → not certified | 0.328 (2048 shots) | 3, 7 | build 2.7 s, Aer 9.4 s, Clifford+T T-count pass 149 s (≈4.08 M approximate T) |

The theoretical P(r) for r=6 is φ(6)/6 = 1/3, and both backends match it. *The 779 s Aer time was measured while another job was running on the same CPU, so treat it as an upper bound. The Qrisp N=21 QCEC check (`v21.py`, 240 s timeout per opt level) had written no result when this report was finalized, so it stays "not certified".

### Qualtran cross-check (resource counting only, not simulated)

`qualtran.bloqs.cryptography.rsa.ModExp(base, mod, exp_bitsize=2n, x_bitsize=n)` with `get_cost_value(…, QECGatesCost())` returns:

- N=15, a=7: 31 qubits, 1,408 `and_bloq`, 32 cswap, 10,561 clifford
- N=21, a=2: 38 qubits, 2,700 `and_bloq`, 50 cswap, 20,401 clifford

At 4 T per AND and 7 T per cswap, that is about 5.9k T for N=15 and 11.1k T for N=21. These are generic, size-scaled counts for the modular exponentiation without the QFT.

## 4. What broke and how I fixed it

1. `qiskit.algorithms.Shor` is gone (`ModuleNotFoundError`), so the module builds QPE itself.
2. Qiskit's circuit library has no modular-N multiplier. It has adders and multipliers modulo \(2^n\) (`ModularAdderGate`, `RGQFTMultiplier`, `HRSCumulativeMultiplier`, …; listed from `dir(qiskit.circuit.library)`). The generic path therefore uses Qrisp.
3. `transpile(basis_gates=[…,"mcx"])` raises `ValueError` in Qiskit 2.6 (non-standard names need a `Target`). I removed `mcx` from the reference basis.
4. QCEC was nondeterministic. With default settings (parallel portfolio including ZX), N=15 line/opt 3 once returned `no_information`. A rerun on the same pair returned `equivalent_up_to_global_phase` (ZX said `probably_not_equivalent`, the DD-alternating checker proved equivalence), and `Operator.equiv` agreed. Fix: `run_zx_checker=False, parallel=False`. That gave 5/5 passes over 5 transpiler seeds and 28/28 in the sweep. Lead's guidance applied: any inconclusive verdict is "not certified".
5. QASM3 round-trip: `qasm3.loads` gives physical `$k` qubits, and QCEC's Qiskit importer then raises `KeyError: <Qubit …>`. Fix: re-home both circuits onto a plain register before checking.
6. `qasm3.loads` needs the extra `qiskit_qasm3_import` package.
7. QCEC does not scale to the N=21 circuits on a 120–240 s budget (12k–36k CX). Verification for anything beyond toy size needs a different oracle (section 6).
8. The Qrisp N=21 compile + Aer run is slow (24 qubits, 36k CX), and Qrisp's own `get_measurement` took about 60 s. N=35 would need about 30 qubits for a statevector (around 16 GB), so I did not attempt it.

## 5. Library verdict and Beauregard comparison

- Best usable modular arithmetic today: Qrisp `QuantumModulus`. It is correct for N=21 on the simulator, and it supports pluggable adders (Gidney, Cuccaro, QCLA, Fourier) per the [Qrisp Shor example page](https://www.qrisp.eu//reference/Examples/Shor.html), with a BigInteger/Jasp path for resource estimation at 2048 bits ([Qrisp BigInteger tutorial](https://www.qrisp.de/general/tutorial/BigInteger.html)). Qualtran is the best resource-counting oracle (bloq cost model) but was not used here as an executable circuit source. Qiskit is the lowering, QASM and simulation backbone.
- [Beauregard](https://arxiv.org/html/quant-ph/0205095) uses 2n+3 qubits with a semiclassical one-control-qubit QFT and O(n³ lg n) gates, and gives 11 qubits for N=15. Our counts:
  - N=15 explicit: 12 qubits (2n counting + n work). It beats any general construction only because the network is specific to 15. It is not general.
  - N=21 Qrisp: 24 qubits, versus 13 for Beauregard with one control qubit, or 22 with a full 2n counting register (4n+2). Montgomery reduction plus adder ancillas cost about 2 qubits over full-register Beauregard.
  - Qualtran ModExp: 31 / 38 qubits.
- Gates: I did not implement Beauregard, so there is no measured comparison of gate counts. To get the 2n+3 figure, qtm_synth needs the semiclassical (iterative) QFT block with mid-circuit measurement. Qrisp exposes `IQPE`/`iterative_qpe`, but I did not test it.

## 6. What a general English-to-Shor block needs

1. Parameter schema: `{algorithm:"shor", N:int, a:int|"random", t:int=2n|2n+1, qft:"full"|"semiclassical", adder:"cuccaro"|"gidney"|"qft"|"qcla", backend:"qrisp"|"qualtran"|"explicit"|"permutation", level:"logical"|"clifford+t"|"native", target:{coupling, basis}, noise:{…}, shots, verify:"qcec"|"sim"|"counts-only"}`. The checker should reject gcd(a,N)≠1 and refuse `permutation` above about 6 work qubits.
2. Block library: QPE shell; controlled in-place modular multiplier (from Qrisp; Qualtran for costs); inverse QFT, full or semiclassical; classical pre-pass (gcd, powers \(a^{2^k}\)); post-pass (continued fractions, gcd, success statistics).
3. Verification oracle, tiered:
   - (a) QCEC for whole-circuit equivalence while it fits (≤ about 15 qubits / a few thousand gates in this spike);
   - (b) per-block checks: QCEC or classical simulation of reversible arithmetic on basis states, since the multiplier is a permutation and can be checked exhaustively on x<N for small n;
   - (c) a statistical check: measured P(r) vs φ(r)/r;
   - (d) Qualtran/Qrisp resource counts vs published estimates.

## 7. Reproduce

```bash
cd spikes/shor
python3 -m venv .venv && . .venv/bin/activate
pip install qiskit qiskit-aer mqt.qcec pytest qualtran qrisp qiskit_qasm3_import
python -m pytest -q tests          # 20 passed in 5.37s
python run_all.py --perm21         # N=15 sweep (~2 min) + N=21 permutation fallback; writes out/
python t21.py                      # N=21 via Qrisp: build/lower/simulate (~15 min on shared CPU)
python v21.py                      # N=21 Qrisp QCEC attempt (240 s timeout per opt level)
```

Tests: order r for every valid base (7 cases), factors recovered after lowering for the 6 factoring bases, base 14 correctly fails, QCEC equivalence for line/heavy-hex × o1/o3, QCEC catches an injected X mutant (`not_equivalent`), and the QASM3 round-trip has equal op counts and is QCEC-equivalent. Result: 20 passed.

## 8. Recommendation, deferrals and risks

Ranked recommendation:
1. Use Qrisp `QuantumModulus` as the modular-arithmetic block for logical Shor circuits, and export to Qiskit.
2. Use Qiskit 2.6 `transpile` for native lowering, Aer for simulation, and OpenQASM 3 as the interchange format.
3. Use MQT QCEC with the deterministic config `run_zx_checker=False, parallel=False` as the equivalence gate for small instances (N=15 class).
4. Use Qualtran `ModExp` cost counting as the resource-estimate oracle, to compare against published estimates.
5. Keep the explicit N=15 networks as the teaching demo and the golden test.

Defer: N=35 and larger simulation, the semiclassical-QFT 2n+3 variant (Qrisp IQPE), exact Clifford+T synthesis with a controlled ε (gridsynth integration), and noise-aware layout.

Top 3 risks:
1. Verification does not scale: QCEC was inconclusive at N=21 within 120–240 s, so any claim beyond toy size needs block-wise or statistical certification.
2. QCEC's default portfolio is nondeterministic (`no_information` once at opt 3). Without a fixed config and a "not certified" rule, CI would be flaky.
3. Clifford+T counts depend on the rotation synthesizer and its ε, which is not controlled here. A mismatch with the literature can be an artefact of ε rather than of the estimator.

## Unverified / open questions

- License, latest release date and last push for each repo: the GitHub API returned nothing from this sandbox.
- Which rotation-synthesis algorithm and ε Qiskit 2.6 uses when the basis is Clifford+T.
- Whether the Qrisp N=21 QCEC run would finish with a longer timeout (no result was logged before finalization).
- Qrisp's `IQPE` for the 2n+3 layout was not tested.
- The Qualtran T totals use the 4-T-per-AND and 7-T-per-cswap conventions; I did not check them against Qualtran's own T-count reporting.
