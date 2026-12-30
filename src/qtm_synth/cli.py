"""Command line: English in, circuit, diagrams and certificate out."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from . import __version__


class _CLIError(Exception):
    """User-facing CLI input error printed as a single line on stderr (exit 2)."""


def _positive_float(text: str) -> float:
    try:
        val = float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid float value: {text!r}") from exc
    if not math.isfinite(val) or val <= 0:
        raise argparse.ArgumentTypeError(f"timeout must be > 0, got {text!r}")
    return val


def _load_circuit(path: str):
    from qiskit import QuantumCircuit, qasm3

    p = Path(path)
    try:
        text = p.read_text()
    except OSError as exc:
        raise _CLIError(f"cannot read circuit file {path!r}: {exc.strerror or exc}") from exc
    try:
        if "OPENQASM 2" in text.split("\n", 3)[0] or "OPENQASM 2" in text[:200]:
            c = QuantumCircuit.from_qasm_str(text)
        else:
            c = qasm3.loads(text)
    except Exception as exc:  # noqa: BLE001
        raise _CLIError(f"invalid OpenQASM in {path!r}: {exc}") from exc
    c.remove_final_measurements(inplace=True)
    return c


def _print_summary(s: dict[str, Any], out: Path | None) -> None:
    it = s["intent"]
    print(f"design      {it['design']}  {json.dumps(it['params'])}")
    print(f"target      {it['target']} ({s['target'].get('qubits')} qubits, {len(s['target'].get('edges', []))} edges), optimization level {it['opt_level']}")
    ref = s["reference_check"]
    print(f"reference   {'pass' if ref.get('ok') else 'FAIL'}")
    for c in ref.get("checks", []):
        print(f"              {'pass' if c.get('ok') else 'FAIL'}  {c.get('name')}: {c.get('detail', '')}")
    lm = s["metrics"].get("logical", {})
    print(f"logical     {lm.get('qubits')} qubits, {lm.get('gates')} gates, depth {lm.get('depth')}")
    for st in s["stages"]:
        m = st.get("metrics_out", {})
        ck = st.get("check", {})
        kept = "" if st.get("kept", True) else "  (not kept)"
        print(f"stage       {st['name']:<24} {m.get('two_qubit_gates', '?'):>5} two-qubit, depth {m.get('depth', '?'):>5}"
              f"   check: {ck.get('verdict', st.get('error', 'error'))} in {ck.get('seconds', 0):.3f} s{kept}")
    e2e = s.get("end_to_end", {})
    if e2e:
        cc = e2e["cross_check"]
        extra = f"; matrix cross-check {'agrees' if cc['ok'] else 'DISAGREES'}" if cc["ran"] else "; matrix cross-check skipped (too wide)"
        print(f"end to end  {e2e['check']['verdict']} in {e2e['check']['seconds']:.3f} s{extra}")
        st = e2e.get("stimuli_check", {})
        if st.get("ran"):
            print(f"            random-input simulation: {st['detail']}")
        if "whole_circuit_attempt" in e2e:
            w = e2e["whole_circuit_attempt"]
            print(f"            whole-circuit attempt: {w['verdict']} after {w['seconds']:.1f} s (recorded, not required)")
    sim = s.get("simulation") or {}
    if sim.get("ran"):
        print(f"simulation  {sim['shots']} shots, noiseless; top outcomes {sim['top_counts']}")
        if "interpretation" in sim:
            print(f"answer      {'ok' if sim['interpretation'].get('ok') else 'NOT ok'}: {sim['interpretation'].get('detail', '')}")
    elif sim.get("note"):
        print(f"simulation  {sim['note']}")
    quality = s["quality_check"]
    label = "not evaluated" if not quality["ran"] else ("pass" if quality["ok"] else "fail")
    print(f"quality     {label}: {quality['detail']}")
    if not s["answer_check"]["ran"]:
        print("answer      not evaluated")
    print(f"circuit     {s['verdict']}   ({s['checks_run']} equivalence checks, {s['seconds_total']} s)")
    if s["verdict"] == "CERTIFIED" and s["answer_ok"] is False:
        print("            the lowering is certified, but the simulated answer is NOT the one asked for; "
              "this run counts as failed")
    for f in s["failures"]:
        print(f"  failure: {f}")
    if out is not None:
        print(f"output      {out}/  (report.md, certificate.json, logical.qasm, lowered.qasm, pipeline.mmd, diagrams)")


def _intent_from_args(a: argparse.Namespace):
    from .intent import Intent, validate

    if getattr(a, "intent_file", None):
        try:
            raw_intent = Path(a.intent_file).read_text()
        except OSError as exc:
            raise _CLIError(f"cannot read intent file {a.intent_file!r}: {exc.strerror or exc}") from exc
        it = Intent.from_json(raw_intent)
        notes: list[str] = []
    else:
        from . import nl

        text = " ".join(a.text)
        pr = nl.parse(text, backend=a.backend)
        if pr.intent is None:
            print("I could not turn that into a design without guessing.", file=sys.stderr)
            for q in pr.questions:
                print(f"  question: {q}", file=sys.stderr)
            for n in pr.notes:
                print(f"  note: {n}", file=sys.stderr)
            raise SystemExit(2)
        it, notes = pr.intent, list(pr.notes)
    over: dict[str, Any] = {}
    if a.target is not None:
        over["target"] = a.target
    if a.opt is not None:
        over["opt_level"] = a.opt
    if a.shots is not None:
        over["shots"] = a.shots
    if a.seed is not None:
        over["seed"] = a.seed
    if over:
        it = validate(type(it)(**{**it.to_dict(), **over}))
    return it, notes


def cmd_design(a: argparse.Namespace) -> int:
    from .pipeline import run_intent

    it, notes = _intent_from_args(a)
    for n in notes:
        print(f"note        {n}")
    out = Path(a.out) if a.out else Path("runs") / f"{it.design}_{it.target}_O{it.opt_level}"
    res = run_intent(it, out, diagrams=not a.no_diagrams, passes=tuple(a.passes or ()), timeout_s=a.timeout,
                     mode=a.mode, whole_attempt_s=a.whole_attempt)
    if a.json:
        print(json.dumps(res.summary, indent=2, sort_keys=True, default=str))
    else:
        _print_summary(res.summary, res.outdir)
        if a.show:
            print()
            print((out / "logical.txt").read_text())
    return 0 if res.ok and res.summary["answer_ok"] else 1


def cmd_parse(a: argparse.Namespace) -> int:
    from . import nl

    pr = nl.parse(" ".join(a.text), backend=a.backend)
    doc = {"intent": pr.intent.to_dict() if pr.intent else None, "questions": pr.questions, "notes": pr.notes,
           "backend": pr.backend}
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0 if pr.intent else 2


def cmd_list(a: argparse.Namespace) -> int:
    from .designs import all_designs

    for name, mod in sorted(all_designs().items()):
        print(f"{name}: {mod.SUMMARY}")
        for p, spec in mod.PARAMS.items():
            d = f", default {spec['default']!r}" if "default" in spec else ", required"
            print(f"    {p} ({spec.get('type', 'int')}{d}): {spec.get('doc', '')}")
    return 0


def cmd_verify(a: argparse.Namespace) -> int:
    from .verify import check_by_matrix, check_equivalence

    x, y = _load_circuit(a.a), _load_circuit(a.b)
    r = check_equivalence(x, y, timeout_s=a.timeout)
    doc = {"check": r.to_dict(), "cross_check": check_by_matrix(x, y) if r.verdict != "rejected_input" else None}
    print(json.dumps(doc, indent=2) if a.json else f"{r.verdict} ({'pass' if r.ok else 'FAIL'}) in {r.seconds:.3f} s" + (f": {r.error}" if r.error else ""))
    return 0 if r.ok else 1


def cmd_draw(a: argparse.Namespace) -> int:
    from . import diagram

    c = _load_circuit(a.file)
    print(diagram.draw_text(c))
    if a.png:
        p = diagram.draw_png(c, a.png)
        print(f"wrote {p}" if p else "circuit too long for a PNG drawing, or matplotlib is missing")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    from .pipeline import recheck

    outdir = Path(a.outdir)
    if not outdir.exists() or not outdir.is_dir():
        raise _CLIError(f"run folder not found: {a.outdir!r}")
    try:
        r = recheck(a.outdir, timeout_s=a.timeout)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise _CLIError(f"cannot check run folder {a.outdir!r}: {exc}") from exc
    print(json.dumps(r, indent=2))
    return 0 if r["ok"] else 1


def cmd_selftest(a: argparse.Namespace) -> int:
    """Corrupt one gate after a stage; the run must be rejected. Then run it clean; it must be certified."""
    from .designs import all_designs
    from .intent import Intent
    from .pipeline import run_intent

    def tamper(stage: str, c):
        if stage == a.stage:
            c = c.copy()
            c.x(0)
        return c

    bad = 0
    for name in sorted(all_designs()):
        clean = run_intent(Intent(name), None, diagrams=False)
        broken = run_intent(Intent(name), None, diagrams=False, _tamper=tamper)
        ok = clean.ok and not broken.ok
        bad += not ok
        print(f"{name:<8} clean: {clean.summary['verdict']:<10} corrupted after {a.stage}: {broken.summary['verdict']:<10} {'ok' if ok else 'PROBLEM'}")
    return 1 if bad else 0


def cmd_oracle(a: argparse.Namespace) -> int:
    try:
        from .optimize import oracle
    except ImportError as e:
        print(f"the oracle optimizer is not available in this build: {e}", file=sys.stderr)
        return 2
    import re

    text = a.spec.strip()
    n = a.n
    tokens = [t.strip() for t in text.split(",") if t.strip()]
    spec: object
    if re.fullmatch(r"[01]+", text) and len(text) >= 2 and len(text) & (len(text) - 1) == 0 and n in (None, len(text).bit_length() - 1):
        spec, n = text, len(text).bit_length() - 1            # truth table, f(0) first
    elif tokens and all(re.fullmatch(r"\d+", t) for t in tokens):
        if n is None:
            print("give the number of variables with -n", file=sys.stderr)
            return 2
        as_bits = all(len(t) == n and set(t) <= {"0", "1"} for t in tokens) and any(int(t) >= 2**n for t in tokens)
        spec = tokens if as_bits else [int(t) for t in tokens]
    else:
        spec = text                                           # an expression in x0, x1, ...
        if n is None:
            found = [int(k) for k in re.findall(r"x(\d+)", text)]
            if not found:
                print("give the number of variables with -n", file=sys.stderr)
                return 2
            n = max(found) + 1
    try:
        circuit, rep = oracle.phase_oracle(spec, n, method=a.method)
    except (ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(rep, indent=2, default=str))
        return 0 if rep["ok"] else 1
    cover = rep["cover"]
    opt = {True: "proved minimum", False: "not proved minimum", None: "optimality unknown"}[cover["certified_optimal"]]
    print(f"function    {n} variables, {len(rep['on_set'])} of {2**n} inputs marked")
    print(f"cover       {cover['cost']} cubes by {cover['method']} ({opt}): {' '.join(cover['cubes'])}")
    for note in cover["meta"].get("topospine_findings", []):
        print(f"  note: {note}")
    print("variant     cubes  two-qubit  checks")
    for name, v in rep["variants"].items():
        mark = "  <- chosen" if name == rep["method"] else ""
        print(f"  {name:<9} {('-' if v.get('n_cubes') is None else v['n_cubes'])!s:>5}  {v.get('two_qubit', '-')!s:>9}  {'pass' if v.get('ok') else 'FAIL'}{mark}")
    print(f"chosen      {rep['method']}: {rep['two_qubit']} two-qubit gates, against {rep['baseline_two_qubit']} for one gate per marked input")
    print(f"verdict     {'all checks pass' if rep['ok'] else 'CHECK FAILED'}")
    if getattr(a, "show", False):
        from .diagram import draw_text

        print(draw_text(circuit))
    return 0 if rep["ok"] else 1


def cmd_mcp(a: argparse.Namespace) -> int:
    from . import mcp_server

    mcp_server.main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qtm-synth", description="English to verified quantum circuits.")
    p.add_argument("--version", action="version", version=f"qtm-synth {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def run_opts(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("-o", "--out", help="output folder (default runs/<design>_<target>_O<level>)")
        sp.add_argument("--target", choices=("line", "grid", "heavy_hex", "full"), help="override the coupling graph")
        sp.add_argument("--opt", type=int, choices=(0, 1, 2, 3), help="override the optimization level")
        sp.add_argument("--shots", type=int)
        sp.add_argument("--seed", type=int)
        sp.add_argument("--passes", nargs="*", help="extra optimizer plugins, for example: zx")
        sp.add_argument("--timeout", type=_positive_float, default=120.0, help="seconds allowed per equivalence check (> 0)")
        sp.add_argument("--mode", choices=("auto", "whole", "blocks"), default="auto",
                        help="check the circuit as one piece, or lower and certify it block by block")
        sp.add_argument("--whole-attempt", type=float, default=0.0, metavar="SECONDS",
                        help="in block mode, also try the whole-circuit check for this long and record the outcome")
        sp.add_argument("--no-diagrams", action="store_true", help="skip PNG drawings")
        sp.add_argument("--show", action="store_true", help="print the logical circuit drawing")
        sp.add_argument("--json", action="store_true", help="print the full summary as JSON")

    d = sub.add_parser("design", help="English request -> circuit, diagrams, certificate")
    d.add_argument("text", nargs="+", help="what you want, in English")
    d.add_argument("--backend", default="rules", help="front end: rules (offline), recorded, llm")
    run_opts(d)
    d.set_defaults(fn=cmd_design)

    r = sub.add_parser("run", help="run a saved intent.json")
    r.add_argument("intent_file")
    run_opts(r)
    r.set_defaults(fn=cmd_design, text=[], backend="rules")

    pa = sub.add_parser("parse", help="English request -> intent JSON, without building anything")
    pa.add_argument("text", nargs="+")
    pa.add_argument("--backend", default="rules")
    pa.set_defaults(fn=cmd_parse)

    sub.add_parser("list", help="list the designs and their parameters").set_defaults(fn=cmd_list)

    v = sub.add_parser("verify", help="check two OpenQASM files for equivalence")
    v.add_argument("a")
    v.add_argument("b")
    v.add_argument("--timeout", type=_positive_float, default=120.0)
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=cmd_verify)

    dr = sub.add_parser("draw", help="draw an OpenQASM file")
    dr.add_argument("file")
    dr.add_argument("--png")
    dr.set_defaults(fn=cmd_draw)

    c = sub.add_parser("check", help="re-run the checks of a finished run from its files")
    c.add_argument("outdir")
    c.add_argument("--timeout", type=_positive_float, default=120.0)
    c.set_defaults(fn=cmd_check)

    s = sub.add_parser("selftest", help="corrupt a stage output for every design; each must be rejected")
    s.add_argument("--stage", default="mapping", choices=("synthesis", "mapping"))
    s.set_defaults(fn=cmd_selftest)

    o = sub.add_parser("oracle", help="minimize a Boolean function and build its phase oracle")
    o.add_argument("spec", help="truth table bits, a list of minterms like 1,3,5, or an expression")
    o.add_argument("-n", type=int, help="number of variables")
    o.add_argument("--method", default="auto")
    o.add_argument("--json", action="store_true")
    o.add_argument("--show", action="store_true", help="print the chosen circuit")
    o.set_defaults(fn=cmd_oracle)

    sub.add_parser("mcp", help="start the MCP server on stdio").set_defaults(fn=cmd_mcp)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    from .intent import IntentError

    try:
        return int(a.fn(a))
    except IntentError as e:
        print(f"intent error: {e}", file=sys.stderr)
        return 2
    except _CLIError as e:
        msg = str(e).splitlines()[0] if str(e) else type(e).__name__
        print(f"error: {msg}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
