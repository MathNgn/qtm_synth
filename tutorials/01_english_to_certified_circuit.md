<!-- Generated from 01_english_to_certified_circuit.ipynb by tutorials/build_tutorial.py. Do not edit by hand. -->

# From an English Request to a Certified Quantum Circuit

This tutorial walks through `qtm_synth`, an Apache-2.0 tool for turning a short English request into a lowered quantum circuit with an equivalence check after every compiler stage, recorded in one certificate. It assumes you know what a qubit, a single-qubit rotation, and a CNOT gate are.

## What `qtm_synth` does, and what it does not claim

`qtm_synth` turns an English request into a typed intent object, builds a logical quantum circuit from a small registry of reviewed designs, and lowers that circuit in stages to a target coupling graph and basis gate set (`rz`, `sx`, `x`, `cx`). Before lowering, it checks the logical circuit against an independent classical reference calculation; after each lowering stage, and again end to end, it runs MQT QCEC to check unitary equivalence up to global phase and to a tolerance of 1e-8. (Long circuits are checked block by block instead; see Section 5.) At the end of a run it writes the stage circuits, diagrams, noiseless simulation counts, and a `certificate.json` that records every check verdict and tool version, with checksums of the files it refers to. The certificate is a record, not a signature: it is not signed.

What `qtm_synth` does not claim matters just as much. A certificate is evidence, not a mathematical proof: it does not establish that MQT QCEC is free of bugs, that the parsed intent matches what you meant, or that the circuit will work on noisy hardware. The built-in simulation is noiseless, and the supported designs are small teaching circuits rather than arbitrary quantum programs.

## 1. One English sentence to a typed intent

The offline front end (`qtm_synth.nl.parse`) maps English to a validated `Intent` dataclass, never to generated circuit code. Omitted parameters are filled from defaults and listed in `notes`. When a request is ambiguous or missing a required parameter, the parser is meant to return `intent=None` and a list of questions instead of guessing. It does not always manage that: on fresh requests it has built from a default without saying so, so read the echoed intent.

```python
import json
from qtm_synth.nl import explain, parse

ok_parse = parse("Prepare a 4-qubit GHZ state on a line")
print("Intent:")
print(json.dumps(ok_parse.intent.to_dict(), indent=2))
print("\nNotes:")
for note in ok_parse.notes:
    print(" -", note)
print("\nRestatement:")
print(explain(ok_parse.intent))
```

```text
Intent:
{
  "design": "ghz",
  "params": {
    "n": 4
  },
  "target": "line",
  "opt_level": 2,
  "shots": 2000,
  "seed": 7,
  "source_text": "Prepare a 4-qubit GHZ state on a line"
}

Notes:
 - Using the default opt_level=2.
 - Using the default shots=2000.
 - Using the default seed=7.

Restatement:
Prepare the n-qubit GHZ state (|0...0> + |1...1>)/sqrt(2). Settings: n=4. Compile for line at optimization level 2; use 2000 shots and seed 7.
```

```python
ambiguous = parse("Grover search on 4 qubits")
print("Intent:", ambiguous.intent)
print("Questions:", ambiguous.questions)
```

```text
Intent: None
Questions: ['Which bit string should Grover mark?']
```

## 2. Lowering and certifying a GHZ circuit

Calling `qtm_synth.pipeline.run_intent` builds the logical circuit, runs the classical reference check, lowers the circuit in stages (`synthesis`, `mapping`, and optionally `cleanup`), checks equivalence after each stage and end to end (per block for long circuits), simulates the lowered circuit noiselessly, and writes all artifacts into an output folder.

```python
import atexit
import shutil
import tempfile
from pathlib import Path
from qtm_synth.pipeline import run_intent

workdir = Path(tempfile.mkdtemp(prefix="qtm_synth_tut_"))
atexit.register(shutil.rmtree, workdir, ignore_errors=True)

ghz_dir = workdir / "ghz"
ghz_run = run_intent(ok_parse.intent, ghz_dir, diagrams=True)

print(f"Verdict: {ghz_run.summary['verdict']} ({ghz_run.summary['checks_run']} checks in {ghz_run.summary['seconds_total']} s)")
print("\nReference checks:")
for chk in ghz_run.summary["reference_check"]["checks"]:
    status = "pass" if chk["ok"] else "FAIL"
    print(f"  [{status}] {chk['name']}: {chk['detail']}")

print("\nStage table:")
header = f"{'stage':<12} {'kept':<5} {'2q gates':>8} {'depth':>6} {'verdict':<30} {'check (s)':>9}"
print(header)
print("-" * len(header))
lm = ghz_run.summary["metrics"]["logical"]
print(f"{'logical':<12} {'yes':<5} {lm['two_qubit_gates']:>8} {lm['depth']:>6} {'(input)':<30} {'':>9}")
for st in ghz_run.summary["stages"]:
    m = st["metrics_out"]
    ck = st["check"]
    kept = "yes" if st.get("kept", True) else "no"
    print(f"{st['name']:<12} {kept:<5} {m['two_qubit_gates']:>8} {m['depth']:>6} {ck['verdict']:<30} {ck['seconds']:>9.4f}")
e2e = ghz_run.summary["end_to_end"]["check"]
print(f"{'end_to_end':<12} {'':<5} {'':>8} {'':>6} {e2e['verdict']:<30} {e2e['seconds']:>9.4f}")
```

```text
Verdict: CERTIFIED (4 checks in 0.653 s)

Reference checks:
  [pass] statevector equals (|0..0>+|1..1>)/sqrt(2): |overlap| = 1.000000000000

Stage table:
stage        kept  2q gates  depth verdict                        check (s)
---------------------------------------------------------------------------
logical      yes          3      4 (input)                                 
synthesis    yes          3      6 equivalent_up_to_global_phase     0.0196
mapping      yes          3      6 equivalent                        0.0020
cleanup      no           3      6 equivalent                        0.0013
end_to_end                         equivalent_up_to_global_phase     0.0018
```

```python
from IPython.display import Image, display
from qtm_synth.diagram import draw_text

for key, label in (("logical", "Logical circuit"), ("lowered", "Lowered circuit")):
    png = ghz_run.summary.get("diagrams", {}).get(key)
    print(label)
    if png and (ghz_dir / png).exists():
        display(Image(filename=str(ghz_dir / png)))
    elif key == "logical":
        print(draw_text(ghz_run.logical))
    elif key == "lowered" and ghz_run.lowered is not None:
        print(draw_text(ghz_run.lowered))
```

```text
Logical circuit
```

![Tutorial output 1](img/fig_01.png)

```text
Lowered circuit
```

![Tutorial output 2](img/fig_02.png)

## 3. Quantum phase estimation on a heavy-hex target

Next I estimate an eigenphase of `0.3125` (which is 5/16 = 10/32) using 5 counting qubits on a `heavy_hex` coupling graph. The pipeline lowers the 6-qubit circuit to the heavy-hex subgraph, checks every stage, simulates it, and decodes the measured counting register back to a phase estimate.

```python
qpe_parse = parse("Phase estimation of phase 0.3125 with 5 bits of precision on heavy hex")
qpe_run = run_intent(qpe_parse.intent, workdir / "qpe", diagrams=False)

lm = qpe_run.summary["metrics"]["logical"]
fm = qpe_run.summary["metrics"]["lowered"]
print(f"Verdict: {qpe_run.summary['verdict']} ({qpe_run.summary['checks_run']} checks in {qpe_run.summary['seconds_total']} s)")
print(f"Logical: {lm['qubits']} qubits, {lm['two_qubit_gates']} two-qubit gates, depth {lm['depth']}")
print(f"Lowered: {fm['qubits']} qubits, {fm['two_qubit_gates']} two-qubit gates, depth {fm['depth']}")
print("Top counts:", qpe_run.summary["simulation"]["top_counts"])
print("Answer:", qpe_run.summary["simulation"]["interpretation"]["detail"])
```

```text
Verdict: CERTIFIED (4 checks in 0.645 s)
Logical: 6 qubits, 14 two-qubit gates, depth 10
Lowered: 6 qubits, 47 two-qubit gates, depth 69
Top counts: {'01010': 2000}
Answer: most frequent outcome 01010 (k=10, 2000/2000 shots): phi_hat = 10/32 = 0.312500, target phi = 0.312500, circular error = 0.000000 (bound 1/32 = 0.031250)
```

## 4. QAOA for MaxCut on a ring

When `gammas` and `betas` are omitted, the QAOA design runs a classical search to pick angles before building the circuit, then records the resolved angles in the run summary so the run is reproducible.

```python
qaoa_parse = parse("QAOA for MaxCut on a 5-node ring with 1 layer")
qaoa_run = run_intent(qaoa_parse.intent, workdir / "qaoa", diagrams=False)

rp = qaoa_run.summary["resolved_params"]
lm = qaoa_run.summary["metrics"]["logical"]
fm = qaoa_run.summary["metrics"]["lowered"]
print(f"Verdict: {qaoa_run.summary['verdict']} ({qaoa_run.summary['checks_run']} checks in {qaoa_run.summary['seconds_total']} s)")
print("Resolved angles: gammas =", [round(x, 4) for x in rp["gammas"]], "betas =", [round(x, 4) for x in rp["betas"]])
print(f"Logical: {lm['two_qubit_gates']} two-qubit gates, depth {lm['depth']}")
print(f"Lowered: {fm['two_qubit_gates']} two-qubit gates, depth {fm['depth']}")
print("Answer:", qaoa_run.summary["simulation"]["interpretation"]["detail"])
```

```text
Verdict: CERTIFIED (4 checks in 0.637 s)
Resolved angles: gammas = [2.3562] betas = [1.1781]
Logical: 5 two-qubit gates, depth 7
Lowered: 18 two-qubit gates, depth 40
Answer: best cut 4/4 (bitstring 01101), mean cut 3.7390 over 2000 shots, optimum_sampled=True
```

## 5. Shor's algorithm for N = 15

Here I factor 15 on a `heavy_hex` target directly from the English sentence. Two caveats apply to the default construction and should be stated plainly:

- By default (`arith="permutation"`), each controlled modular multiplier is compiled by reversible permutation synthesis on `n + 1` qubits with no ancillas. That makes the N = 15 circuit compact enough for MQT QCEC to certify whole in a few seconds, but its gate count grows exponentially with the bit length of N and does not scale.
- The scalable adder-based construction (`params={"arith": "qft_adder"}`) uses Beauregard's QFT adders. That whole-circuit form is larger than MQT QCEC can certify as a single piece within the default timeout (it must be lowered and certified block by block instead), so I do not run it in this notebook.

```python
shor_parse = parse("Factor 15 with Shor's algorithm on a heavy-hex device")
shor_run = run_intent(shor_parse.intent, workdir / "shor", diagrams=False)

rp = shor_run.summary["resolved_params"]
lm = shor_run.summary["metrics"]["logical"]
fm = shor_run.summary["metrics"]["lowered"]
print(f"Verdict: {shor_run.summary['verdict']} (mode={shor_run.summary['mode']}, {shor_run.summary['checks_run']} checks in {shor_run.summary['seconds_total']} s)")
print(f"Resolved params: N={rp['N']}, a={rp['a']}, precision={rp['precision']}, arith={rp['arith']!r}")
print(f"Logical: {lm['qubits']} qubits, {lm['gates']} gates ({lm['two_qubit_gates']} two-qubit, {lm['multi_qubit_gates']} wider), depth {lm['depth']}")
print(f"Lowered: {fm['qubits']} qubits, {fm['gates']} gates ({fm['two_qubit_gates']} two-qubit), depth {fm['depth']}")
print("Answer:", shor_run.summary["simulation"]["interpretation"]["detail"])
```

```text
Verdict: CERTIFIED (mode=whole, 4 checks in 2.331 s)
Resolved params: N=15, a=7, precision=8, arith='permutation'
Logical: 12 qubits, 71 gates (32 two-qubit, 22 wider), depth 38
Lowered: 12 qubits, 1104 gates (438 two-qubit), depth 694
Answer: 1503/2000 shots (75.1%) gave nontrivial factors of 15 via continued fractions and gcd(a^(r/2) +- 1, N) with a=7, t=8
```

## 6. Inspecting `certificate.json` and re-checking from disk

Every run folder contains `certificate.json` alongside the OpenQASM 3 files for each kept stage. The certificate states both what it establishes and what it does not establish, records exact tool versions, and records a checksum of its own body and of every circuit file. `qtm_synth.pipeline.recheck` verifies those checksums, builds the logical circuit again from the intent, repeats the reference check, and re-runs MQT QCEC on the saved files of every kept stage. It compares `lowered.qasm`, the file you would run, with the rebuilt circuit (in block mode, with the checked blocks joined end to end, as text). It reads the recorded answer check and does not repeat the simulation. The checksums catch edits to a run. They are not signatures and cannot tell a run from a complete, deliberately regenerated one.

```python
cert = json.loads((ghz_dir / "certificate.json").read_text())
print("Verdict:", cert["verdict"])
print("\nWhat this establishes:")
for item in cert["what_this_establishes"]:
    print(" -", item)
print("\nWhat this does not establish:")
for item in cert["what_this_does_not_establish"]:
    print(" -", item)
print("\nTool versions:")
for k, v in sorted(cert["tool_versions"].items()):
    print(f"  {k:<12} {v}")
```

```text
Verdict: CERTIFIED

What this establishes:
 - The logical circuit agrees with an independent classical reference computation (reference_check), on the input the design specifies.
 - Each lowering stage output was reported equivalent to its input by the named checker.
 - The final circuit was reported equivalent to the logical circuit by the named checker.

What this does not establish:
 - That the checker itself is free of bugs.
 - That the intent is what the person meant.
 - Anything about behaviour on real hardware; the simulation is noiseless.
 - Equality of global phase: verdicts are up to one overall phase factor.
 - Exact equality: the checker accepts differences below its numerical thresholds (QCEC trace and fidelity thresholds of 1e-8; in tests an extra rotation of 3e-8 rad was rejected and one of 2e-8 rad was accepted).
 - That the logical circuit is right as a full unitary: the reference check tests the design on its specified input, so a gate that does nothing on that input is not detected.
 - That the measured answer is useful: the verdict covers the reference check and the lowering. The answer check on the simulated counts is recorded separately under answer_check.
 - Tamper resistance: the hashes are integrity checksums and the certificate is not signed.

Tool versions:
  mcp          2.4.1
  mqt.core     3.12.0
  mqt.qcec     3.12.1
  numpy        2.5.5
  python       3.14.8
  pyzx         0.10.9
  qiskit       2.6.3
  qiskit-aer   0.18.4
  qtm_synth    0.1.0.dev0
  topospine    0.2.0 (source checkout)
```

```python
from qtm_synth.pipeline import recheck

rechecked = recheck(ghz_dir)
print("Recheck ok:", rechecked["ok"])
print("Problems:", rechecked["problems"])
for chk in rechecked["checks"]:
    print(f"  {chk['stage']:<12} ok={chk['ok']}  verdict={chk['verdict']}")
```

```text
Recheck ok: True
Problems: []
  synthesis    ok=True  verdict=equivalent_up_to_global_phase
  mapping      ok=True  verdict=equivalent
  end_to_end   ok=True  verdict=equivalent_up_to_global_phase
```

## 7. Breaking a stage on purpose

A certificate pipeline is only useful if it actually rejects a broken pass. `run_intent` accepts a test hook `_tamper(stage_name, circuit)` that modifies a stage output right before the checker sees it. Below I append a `1e-3` radian `rz` rotation on qubit 0 after the `mapping` stage. The checker rejects `mapping`, stops the pipeline before `cleanup`, and marks the run `REJECTED`.

```python
def inject_small_rotation(stage_name, circuit):
    if stage_name == "mapping":
        corrupted = circuit.copy()
        corrupted.rz(1e-3, 0)
        return corrupted
    return circuit

bad_run = run_intent(ok_parse.intent, workdir / "ghz_tampered", diagrams=False, _tamper=inject_small_rotation)
print("Verdict:", bad_run.summary["verdict"])
print("Failures:", bad_run.summary["failures"])
print("\nStages recorded:")
for st in bad_run.summary["stages"]:
    print(f"  {st['name']:<12} ok={st['ok']}  verdict={st['check']['verdict']}")
```

```text
Verdict: REJECTED
Failures: ['stage mapping: checker verdict not_equivalent']

Stages recorded:
  synthesis    ok=True  verdict=equivalent_up_to_global_phase
  mapping      ok=False  verdict=not_equivalent
```

## 8. Grover search with a minimized phase oracle

The `grover` design builds a phase oracle `|x> -> (-1)^f(x) |x>` using `qtm_synth.optimize.oracle.phase_oracle`, which compares several verified constructions and selects the one with the fewest two-qubit gates after basis lowering.

Minimum sum-of-products (SOP) is not the right objective for phase oracles: each multi-controlled Z gate multiplies the amplitude by -1, so a list of cubes computes the XOR (ESOP) of the cubes rather than their OR (SOP), and overlapping cubes in a minimum SOP cover cancel on their intersection.

```python
grover_parse = parse('Grover search on 4 qubits with marked=["0011","0111","1011"]')
grover_run = run_intent(grover_parse.intent, workdir / "grover", diagrams=False)

meta = grover_run.logical.metadata
print(f"Verdict: {grover_run.summary['verdict']} ({grover_run.summary['checks_run']} checks in {grover_run.summary['seconds_total']} s)")
print(f"Oracle chosen: {meta['oracle_method']} ({meta['oracle_two_qubit']} two-qubit gates vs {meta['oracle_baseline_two_qubit']} for minterm baseline)")
print("Answer:", grover_run.summary["simulation"]["interpretation"]["detail"])
```

```text
Verdict: CERTIFIED (4 checks in 0.861 s)
Oracle chosen: diagonal (14 two-qubit gates vs 42 for minterm baseline)
Answer: 1883/2000 shots on marked states; theory 0.9492 (pass band 5 sigma = 0.0245)
```

```python
from qtm_synth.optimize.oracle import phase_oracle

_, report = phase_oracle("(x0 & x1) | (x0 & x2) | (x1 & x2)", 4)
print("Minimum SOP cover:", report["cover"]["cubes"])
print("SOP cover is disjoint:", report["sop_cover_is_disjoint"])
print(f"Chosen method: {report['method']} ({report['two_qubit']} two-qubit gates vs {report['baseline_two_qubit']} baseline)\n")

print(f"{'method':<10} {'cubes':>6} {'2q gates':>9} {'depth':>6} {'checked ok':>11}")
print("-" * 46)
for name, row in report["variants"].items():
    cubes = "-" if row.get("n_cubes") is None else str(row["n_cubes"])
    print(f"{name:<10} {cubes:>6} {row['two_qubit']:>9} {row['depth']:>6} {str(row['ok']):>11}")
```

```text
Minimum SOP cover: ['-11-', '1-1-', '11--']
SOP cover is disjoint: False
Chosen method: diagonal (3 two-qubit gates vs 112 baseline)

method      cubes  2q gates  depth  checked ok
----------------------------------------------
minterm         8       112    209        True
dsop            3        12     29        True
sop_ie          3         3     11        True
pprm            3         3     11        True
fprm            3         3     11        True
esop            3         3     11        True
diagonal        -         3      8        True
```

## 9. Exercises

1. **Threshold of detection**: Using the `_tamper` hook from Section 7 on the 4-qubit GHZ circuit, sweep the injected `rz` angle down by powers of ten (`1e-3`, `1e-4`, `1e-5`, and so on) to find the smallest angle error that MQT QCEC still rejects. (In the review runs, on a 3-qubit GHZ circuit and a 5-qubit phase estimation, an extra rotation of 3e-8 rad was rejected and one of 2e-8 rad was accepted; the checker's default thresholds on its distance measure are 1e-8. Below that, a certificate says nothing.)
2. **Target topology cost**: Run the 5-node ring QAOA circuit on all four coupling targets (`full`, `grid`, `heavy_hex`, `line`) at `opt_level=2`, and compare the lowered two-qubit gate counts and circuit depths.
3. **Parser edge cases**: Write three English requests that you expect the offline rules front end to handle, pass them to `qtm_synth.nl.parse`, and note any request that silently falls back to defaults or returns an unexpected question.
4. **Optimization levels**: Run the 5-bit phase estimation circuit on `heavy_hex` at `opt_level` 0, 1, 2, and 3, and compare the lowered two-qubit gate count, depth, and total check time.
5. **Disk tampering**: In a copy of a certified GHZ run folder, edit one gate inside `stages/02_mapping.qasm`, then call `qtm_synth.pipeline.recheck` on that folder and examine every item in `problems` and `checks`.

---

This work is AI-assisted and AI-generated using Perplexity Computer, with Anthropic, Google, and OpenAI models, under the direction of Alan J. Coppola. Errors remain the author's.
