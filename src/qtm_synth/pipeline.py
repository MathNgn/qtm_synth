"""One run: intent -> logical circuit -> reference check -> staged lowering -> simulation -> certificate."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from qiskit import ClassicalRegister, QuantumCircuit, qasm3

from . import certificate as cert_mod
from . import diagram
from .designs import get_design
from .intent import Intent, validate
from .lower import lower_blocks, lower_circuit, metrics
from .verify import tool_versions

MAX_SIM_QUBITS = 24
# Above this many logical gates a design that can describe itself as a sequence of
# blocks is lowered and certified block by block (mode "auto").
BLOCK_THRESHOLD_GATES = 200


@dataclass
class RunResult:
    ok: bool
    summary: dict[str, Any]
    outdir: Path | None = None
    logical: QuantumCircuit | None = None
    lowered: QuantumCircuit | None = None
    certificate: dict[str, Any] = field(default_factory=dict)


def measured(lowered: QuantumCircuit, final: list[int], readout: list[int]) -> QuantumCircuit:
    """Lowered circuit plus measurements: logical qubit readout[k] goes to classical bit k."""
    m = QuantumCircuit(lowered.num_qubits)
    m.compose(lowered, range(lowered.num_qubits), inplace=True)
    creg = ClassicalRegister(len(readout), "c")
    m.add_register(creg)
    for k, q in enumerate(readout):
        m.measure(final[q], creg[k])
    return m


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def simulate(circuit: QuantumCircuit, shots: int, seed: int) -> dict[str, int]:
    from qiskit_aer import AerSimulator

    sim = AerSimulator(max_parallel_threads=1)
    return dict(sim.run(circuit, shots=shots, seed_simulator=seed).result().get_counts())


def run_intent(intent: Intent, outdir: str | Path | None = None, *, diagrams: bool = True,
               passes: tuple[str, ...] = (), timeout_s: float = 120.0, mode: str = "auto",
               whole_attempt_s: float = 0.0, _tamper=None) -> RunResult:
    """mode: "whole" checks the circuit as one piece; "blocks" lowers and certifies it
    block by block (the design must provide blocks(params)); "auto" picks blocks for
    long circuits of designs that provide them."""
    if mode not in ("auto", "whole", "blocks"):
        raise ValueError("mode must be auto, whole or blocks")
    intent = validate(intent)
    mod = get_design(intent.design)
    t_start = time.perf_counter()

    # A design may fill in values it computes itself (angles found by a classical
    # search, an automatically chosen base).  They are recorded, so a run can be repeated.
    resolve = getattr(mod, "resolve_params", None)
    params = dict(resolve(dict(intent.params))) if resolve is not None else dict(intent.params)
    logical = mod.build(params)
    blocks_fn = getattr(mod, "blocks", None)
    if mode == "blocks" and blocks_fn is None:
        raise ValueError(f"design {intent.design!r} does not describe itself as blocks")
    use_blocks = mode == "blocks" or (mode == "auto" and blocks_fn is not None
                                      and logical.size() > BLOCK_THRESHOLD_GATES)
    blocks = None
    if use_blocks:
        blocks = [(str(name), c) for name, c in blocks_fn(params)]
        if len(blocks) < 2:
            use_blocks, blocks = False, None
    if use_blocks:
        # The logical circuit is, by definition, the blocks one after another.
        logical = QuantumCircuit(logical.num_qubits, name=logical.name)
        for _, b in blocks:
            logical.compose(b, range(logical.num_qubits), inplace=True)
    reference = mod.reference_check(params, logical)
    readout = list(mod.readout(params))

    if use_blocks:
        low = lower_blocks(blocks, target=intent.target, opt_level=intent.opt_level, seed=intent.seed,
                           passes=passes, timeout_s=timeout_s, whole_attempt_s=whole_attempt_s, _tamper=_tamper)
    else:
        low = lower_circuit(logical, target=intent.target, opt_level=intent.opt_level, seed=intent.seed,
                            passes=passes, timeout_s=timeout_s, _tamper=_tamper)

    simulation: dict[str, Any] = {"ran": False}
    if low.ok and low.circuit.num_qubits <= MAX_SIM_QUBITS and readout:
        mc = measured(low.circuit, low.layout["final"], readout)
        counts = simulate(mc, intent.shots, intent.seed)
        top = dict(sorted(counts.items(), key=lambda kv: -kv[1])[:8])
        simulation = {"ran": True, "shots": intent.shots, "seed": intent.seed, "simulator": "qiskit-aer, noiseless",
                      "distinct_outcomes": len(counts), "top_counts": top}
        if hasattr(mod, "interpret"):
            simulation["interpretation"] = mod.interpret(params, counts)
    elif low.ok:
        simulation["note"] = f"skipped: {low.circuit.num_qubits} qubits is over the simulation limit of {MAX_SIM_QUBITS}"

    files: dict[str, str] = {}
    out = Path(outdir) if outdir is not None else None
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "stages").mkdir(exist_ok=True)

        def emit(rel: str, text: str) -> None:
            # Every circuit and the intent are recorded by the hash of the file as written.
            (out / rel).write_text(text)
            files[rel] = _sha256_text(text)

        emit("intent.json", intent.to_json() + "\n")
        for k, (name, c) in enumerate(low.stage_circuits):
            emit(f"stages/{k:02d}_{name}.qasm", qasm3.dumps(c))
        emit("logical.qasm", qasm3.dumps(logical))
        if low.ok:
            emit("lowered.qasm", qasm3.dumps(measured(low.circuit, low.layout["final"], readout)))

    lowering = low.to_dict()
    reference = {**reference, "resolved_params": params}
    cert = cert_mod.make_certificate(intent=intent.to_dict(), reference=reference, lowering=lowering,
                                     simulation=simulation, versions=tool_versions(), files=files)
    answer_ok = cert["answer_check"]["ok"]
    certified = cert["verdict"] == cert_mod.CERTIFIED
    summary: dict[str, Any] = {
        "verdict": cert["verdict"],
        # ok means both: the lowering is certified AND the simulated answer is the right one.
        # A correctly lowered circuit can still give a useless answer (Shor with an unlucky base).
        "ok": certified and answer_ok is True,
        "certified": certified,
        "answer_ok": answer_ok,
        "answer_check": cert["answer_check"],
        "quality_check": cert["quality_check"],
        "failures": cert["failures"],
        "intent": intent.to_dict(),
        "resolved_params": params,
        "design_summary": mod.SUMMARY,
        "reference_check": reference,
        "target": low.target,
        "stages": low.stages,
        "end_to_end": low.end_to_end,
        "layout": low.layout,
        "metrics": low.metrics or {"logical": metrics(logical)},
        "simulation": simulation,
        "mode": "blocks" if use_blocks else "whole",
        "checks_run": (sum(s.get("checks_run", 0) for s in low.stages) if use_blocks
                       else sum(1 for s in low.stages if "check" in s) + (1 if low.end_to_end else 0)),
        "seconds_total": round(time.perf_counter() - t_start, 3),
        "certificate_sha256": cert["certificate_sha256"],
    }

    if out is not None:
        cert_mod.write(cert, out / "certificate.json")
        mermaid = diagram.pipeline_mermaid(summary)
        (out / "pipeline.mmd").write_text(mermaid)
        (out / "logical.txt").write_text(diagram.draw_text(logical) + "\n")
        if low.ok:
            (out / "lowered.txt").write_text(diagram.draw_text(low.circuit) + "\n")
        pngs: dict[str, str] = {}
        if diagrams:
            try:
                if diagram.draw_png(logical, out / "logical.png"):
                    pngs["logical"] = "logical.png"
                if low.ok and diagram.draw_png(low.circuit, out / "lowered.png"):
                    pngs["lowered"] = "lowered.png"
                if low.ok and low.target.get("edges") and diagram.draw_target_png(
                        low.target["edges"], low.circuit.num_qubits, out / "target.png",
                        initial=low.layout["initial"][: logical.num_qubits]):
                    pngs["target"] = "target.png"
            except Exception as e:  # a drawing problem must never change the verdict
                summary["diagram_error"] = f"{type(e).__name__}: {e}"
        summary["diagrams"] = pngs
        (out / "report.md").write_text(report_markdown(summary, mermaid, diagram.draw_text(logical)))
        (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n")

    return RunResult(ok=summary["ok"], summary=summary, outdir=out, logical=logical,
                     lowered=low.circuit if low.ok else None, certificate=cert)


def report_markdown(summary: dict[str, Any], mermaid: str, logical_text: str) -> str:
    it = summary["intent"]
    lines = [f"# qtm_synth run: {it['design']}", ""]
    if it.get("source_text"):
        lines += [f"Request: \"{it['source_text']}\"", ""]
    lines += [f"Circuit verdict: **{summary['verdict']}**", ""]
    for label, key in (("Expected performance", "quality_check"), ("Sampled answer", "answer_check")):
        check = summary[key]
        status = "not evaluated" if not check["ran"] else ("pass" if check["ok"] else "fail")
        lines += [f"{label}: **{status}**. {check['detail']}", ""]
    if summary["failures"]:
        lines += ["Failures:", ""] + [f"- {f}" for f in summary["failures"]] + [""]
    lines += ["## Intent", "", "```json", json.dumps(it, indent=2, sort_keys=True), "```", ""]
    lines += ["## Pipeline", "", "```mermaid", mermaid.rstrip(), "```", ""]
    lines += ["## Reference check", ""]
    for c in summary["reference_check"].get("checks", []):
        lines.append(f"- {'pass' if c.get('ok') else 'FAIL'}: {c.get('name')} ({c.get('detail', '')})")
    lines += ["", "## Stages", "", "| stage | kept | two-qubit gates | depth | checker verdict | check seconds |", "|---|---|---|---|---|---|"]
    lm = summary["metrics"].get("logical", {})
    lines.append(f"| logical | yes | {lm.get('two_qubit_gates', '')} (+{lm.get('multi_qubit_gates', 0)} wider) | {lm.get('depth', '')} | | |")
    for s in summary["stages"]:
        m = s.get("metrics_out", {})
        ck = s.get("check", {})
        lines.append(f"| {s['name']} | {'yes' if s.get('kept', True) else 'no'} | {m.get('two_qubit_gates', '')} | {m.get('depth', '')} | {ck.get('verdict', s.get('error', ''))} | {ck.get('seconds', '')} |")
    e2e = summary.get("end_to_end", {})
    if e2e:
        lines += ["", f"End to end: {e2e['check']['verdict']} in {e2e['check']['seconds']} s. "
                  f"Matrix cross-check: {e2e['cross_check']['detail']}"
                  + (f" (result: {'agrees' if e2e['cross_check']['ok'] else 'DISAGREES'})." if e2e['cross_check']['ran'] else ".")]
        st = e2e.get("stimuli_check", {})
        if st.get("ran"):
            lines += ["", f"Simulation on random inputs ({st['engine']}): {st['detail']}."]
        if e2e.get("mode") == "blocks":
            lines += ["", "This run was certified block by block. The checker saw each block and its lowering, "
                      "never the whole circuit. The whole-circuit claim rests on the fact that a product of "
                      "equivalent blocks is equivalent."]
        if "whole_circuit_attempt" in e2e:
            w = e2e["whole_circuit_attempt"]
            lines += ["", f"Whole-circuit attempt (not required): {w['verdict']} after {w['seconds']} s."]
    sim = summary.get("simulation") or {}
    if sim.get("ran"):
        lines += ["", "## Simulation", "", f"{sim['shots']} shots, noiseless, seed {sim['seed']}. Most frequent outcomes: `{sim['top_counts']}`."]
        if "interpretation" in sim:
            lines += ["", f"Answer: {sim['interpretation'].get('detail', '')} ({'ok' if sim['interpretation'].get('ok') else 'NOT ok'})"]
    for key, title in (("logical", "Logical circuit"), ("lowered", "Lowered circuit"), ("target", "Target and placement")):
        if key in summary.get("diagrams", {}):
            lines += ["", f"## {title}", "", f"![{title}]({summary['diagrams'][key]})"]
    lines += ["", "## Logical circuit (text)", "", "```", logical_text, "```", ""]
    return "\n".join(lines)


def _split_measurements(c: QuantumCircuit) -> tuple[QuantumCircuit, dict[int, int]]:
    """A measured circuit as (unitary part, {classical bit: qubit})."""
    body = QuantumCircuit(c.num_qubits)
    readout: dict[int, int] = {}
    for inst in c.data:
        qs = [c.find_bit(q).index for q in inst.qubits]
        if inst.operation.name == "measure":
            readout[c.find_bit(inst.clbits[0]).index] = qs[0]
        elif inst.operation.name != "barrier":
            if any(q in readout.values() for q in qs):
                raise ValueError("a gate acts after a measurement")
            body.append(inst.operation, qs)
    return body, readout


def recheck(outdir: str | Path, *, timeout_s: float = 120.0) -> dict[str, Any]:
    """Check a finished run again, starting from its intent and the files on disk.

    1. Every file recorded in the certificate is present and unchanged.
    2. The logical circuit is built again from the intent; the circuit on disk must
       be that circuit, and it must pass the design's reference check again.
    3. Every kept stage (or every block) is compared again by the equivalence checker.
    4. `lowered.qasm`, the file a person would run, must be the last checked circuit
       followed by measurements on the wires the layout and the design call for.

    The certificate is not signed.  This detects edits to the files of a run.  It
    cannot tell a run from another complete, valid run for a different intent.
    """
    from qiskit import qasm3 as q3

    from .lower import embed, undo_permutation
    from .verify import check_equivalence, plain

    out = Path(outdir)
    cert = json.loads((out / "certificate.json").read_text())
    problems: list[str] = []
    checks: list[dict[str, Any]] = []

    def done() -> dict[str, Any]:
        answer = cert.get("answer_check", {})
        circuit_ok = not problems and cert.get("verdict") == cert_mod.CERTIFIED
        if answer.get("ran") and not answer.get("ok") and "the recorded answer check failed" not in problems:
            problems.append("the recorded answer check failed")
        return {"ok": circuit_ok and answer.get("ok") is True,
                "certified": circuit_ok, "recorded_answer_check": answer,
                "recorded_quality_check": cert.get("quality_check"),
                "recorded_verdict": cert.get("verdict"), "problems": problems, "checks": checks}

    def same(a: QuantumCircuit, b: QuantumCircuit, what: str, *, allow_checker: bool = True) -> bool:
        """Is `b` the circuit `a`?  Same text, or (for small cases) a checker verdict."""
        if a.num_qubits != b.num_qubits:
            problems.append(f"{what}: widths differ")
            return False
        if q3.dumps(plain(a)) == q3.dumps(plain(b)):
            return True
        r = check_equivalence(a, b, timeout_s=timeout_s) if allow_checker else None
        if r is not None:
            checks.append({"stage": what, "verdict": r.verdict, "ok": r.ok})
        if r is None or not r.ok:
            problems.append(f"{what}: " + (r.verdict if r is not None else "the circuits differ"))
            return False
        return True

    if not cert_mod.self_consistent(cert):
        problems.append("certificate hash does not match its contents")
    files = cert.get("files", {})
    texts: dict[str, str] = {}
    for rel, sha in files.items():
        path = out / rel
        if not path.is_file():
            problems.append(f"{rel}: missing")
            continue
        texts[rel] = path.read_text()
        if _sha256_text(texts[rel]) != sha:
            problems.append(f"{rel}: differs from the certificate")
    for rel in ("intent.json", "logical.qasm", "lowered.qasm"):
        if rel not in files:
            problems.append(f"{rel}: not recorded in the certificate")
    if problems:
        return done()

    # Start again from the intent.
    try:
        intent = validate(Intent.from_dict(cert["intent"]))
        if json.loads(texts["intent.json"]) != cert["intent"]:
            problems.append("intent.json differs from the intent in the certificate")
        mod = get_design(intent.design)
        resolve = getattr(mod, "resolve_params", None)
        params = dict(resolve(dict(intent.params))) if resolve is not None else dict(intent.params)
        blocks_mode = cert["lowering"].get("end_to_end", {}).get("mode") == "blocks"
        if blocks_mode:
            blocks = [plain(c) for _, c in mod.blocks(params)]
            logical = QuantumCircuit(blocks[0].num_qubits)
            for b in blocks:
                logical.compose(b, range(logical.num_qubits), inplace=True)
        else:
            blocks, logical = [], mod.build(params)
        reference = mod.reference_check(params, logical)
        readout = list(mod.readout(params))
        circuits = {rel.split("/")[-1].split("_", 1)[1].removesuffix(".qasm"): q3.loads(text)
                    for rel, text in texts.items() if rel.startswith("stages/")}
        lowered_body, measured_wires = _split_measurements(q3.loads(texts["lowered.qasm"]))
        logical_file = q3.loads(texts["logical.qasm"])
    except Exception as e:
        problems.append(f"could not rebuild the run from its intent: {type(e).__name__}: {e}")
        return done()
    if not reference.get("ok"):
        problems.append("reference check failed on the circuit rebuilt from the intent")
    same(logical, logical_file, "logical.qasm against the circuit rebuilt from the intent",
         allow_checker=not blocks_mode)
    lay = cert["lowering"]["layout"]

    if blocks_mode:
        stages = cert["lowering"]["stages"]
        if len(stages) != len(blocks):
            problems.append(f"the certificate lists {len(stages)} blocks; the design has {len(blocks)}")
        pos = list(lay["initial"])
        joined: QuantumCircuit | None = None
        for k, (st, block) in enumerate(zip(stages, blocks)):
            a, b = circuits.get(f"block{k:02d}_in"), circuits.get(f"block{k:02d}")
            wm = st.get("wire_map", {})
            if a is None or b is None or not wm:
                problems.append(f"block {k}: circuits or wire map missing")
                continue
            if not same(block, a, f"block {k} against the block rebuilt from the intent"):
                continue
            if wm["initial"] != pos:
                problems.append(f"block {k}: does not start where block {k - 1} ended")
            r = check_equivalence(embed(a, wm["initial"], b.num_qubits),
                                  undo_permutation(b, wm["initial"], wm["final"]), timeout_s=timeout_s)
            checks.append({"stage": st["name"], "verdict": r.verdict, "ok": r.ok})
            if not r.ok:
                problems.append(f"{st['name']}: {r.verdict}")
            pos = list(wm["final"])
            if joined is None:
                joined = QuantumCircuit(b.num_qubits)
            joined.compose(b, range(b.num_qubits), inplace=True)
        if pos != lay["final"]:
            problems.append("the last block does not end at the recorded final placement")
        if joined is not None:
            same(joined, lowered_body, "lowered.qasm against the checked blocks joined end to end",
                 allow_checker=False)
    else:
        cur = circuits.get("logical")
        if cur is None:
            problems.append("no logical circuit among the stage files")
            return done()
        if not same(logical, cur, "stage 00 against the circuit rebuilt from the intent"):
            return done()
        for st in cert["lowering"]["stages"]:
            if not st.get("kept", True):
                continue
            if st["name"] not in circuits:
                problems.append(f"stage {st['name']}: file missing")
                continue
            nxt = circuits[st["name"]]
            wm = st["wire_map"]
            r = check_equivalence(embed(cur, wm["initial"], nxt.num_qubits),
                                  undo_permutation(nxt, wm["initial"], wm["final"]), timeout_s=timeout_s)
            checks.append({"stage": st["name"], "verdict": r.verdict, "ok": r.ok})
            if not r.ok:
                problems.append(f"stage {st['name']}: {r.verdict}")
            cur = nxt
        # End to end, on the circuit a person would run, against the circuit rebuilt from the intent.
        if len(lay["initial"]) != logical.num_qubits or max(lay["initial"], default=0) >= lowered_body.num_qubits:
            problems.append("the recorded layout does not fit the circuits")
        else:
            r = check_equivalence(embed(logical, lay["initial"], lowered_body.num_qubits),
                                  undo_permutation(lowered_body, lay["initial"], lay["final"]), timeout_s=timeout_s)
            checks.append({"stage": "end_to_end", "verdict": r.verdict, "ok": r.ok})
            if not r.ok:
                problems.append(f"end to end (lowered.qasm against the intent): {r.verdict}")
    try:
        expected = {k: lay["final"][q] for k, q in enumerate(readout)}
    except (IndexError, TypeError):
        expected = None
    if measured_wires != expected:
        problems.append("lowered.qasm does not measure the wires the layout and the design call for")
    return done()
