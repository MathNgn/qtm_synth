"""Run every registered design on every target and record what was certified.

    python bench/designs/run_matrix.py [--repeats 3] [--timeout 60]

Writes bench/results/designs_matrix.json and designs_matrix.md.  Nothing is
dropped: a run that is rejected or errors is a row like any other.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from qtm_synth.intent import TARGETS, Intent
from qtm_synth.pipeline import run_intent
from qtm_synth.verify import tool_versions

CASES = [
    ("ghz", {"n": 5}),
    ("ghz", {"n": 12}),
    ("qpe", {"precision": 5}),
    ("qpe", {"precision": 8, "phase": 1 / 3}),
    ("qaoa", {"graph": "ring", "n": 4, "p": 1}),
    ("qaoa", {"graph": "complete", "n": 5, "p": 2}),
    ("grover", {"n": 3}),
    ("grover", {"n": 5, "marked": ["10110", "00011"]}),
    ("shor", {"N": 15}),
    ("shor", {"N": 15, "arith": "qft_adder"}),
    ("shor", {"N": 21}),
]
# Long cases are run once per target; the rest are repeated.
ONCE = {("shor", 21), ("shor", "qft_adder")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args()
    out = Path(__file__).resolve().parents[1] / "results"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for design, params in CASES:
        for target in TARGETS:
            verdicts, secs, last = [], [], None
            long = (design, params.get("N")) in ONCE or (design, params.get("arith")) in ONCE
            repeats = 1 if long else args.repeats
            for _ in range(repeats):
                t0 = time.perf_counter()
                try:
                    r = run_intent(Intent(design, dict(params), target), None, diagrams=False,
                                   timeout_s=args.timeout)
                    s = r.summary
                    verdicts.append(s["verdict"] if s["answer_ok"] else s["verdict"] + "/answer-wrong")
                    last = s
                except Exception as e:  # recorded, not hidden
                    verdicts.append(f"ERROR {type(e).__name__}: {e}"[:120])
                secs.append(time.perf_counter() - t0)
            row = {"design": design, "params": params, "target": target, "verdicts": verdicts,
                   "certified": sum(v == "CERTIFIED" for v in verdicts), "repeats": repeats,
                   "seconds_median": sorted(secs)[len(secs) // 2]}
            if last is not None:
                m = last["metrics"]
                row.update({"mode": last["mode"], "checks": last["checks_run"],
                            "qubits": m["logical"]["qubits"], "logical_gates": m["logical"]["gates"],
                            "two_qubit": m["lowered"]["two_qubit_gates"], "depth": m["lowered"]["depth"],
                            "failures": last["failures"]})
            rows.append(row)
            print(f"{design:7s} {json.dumps(params):42s} {target:10s} {row['certified']}/{repeats} "
                  f"{row.get('two_qubit', '-')!s:>6} 2q  {row['seconds_median']:.2f} s", flush=True)
    total = sum(r["repeats"] for r in rows)
    good = sum(r["certified"] for r in rows)
    doc = {"tool_versions": tool_versions(), "repeats": args.repeats, "timeout_s": args.timeout,
           "runs": total, "certified": good, "rows": rows}
    (out / "designs_matrix.json").write_text(json.dumps(doc, indent=2))
    lines = ["# Design by target matrix", "",
             f"Command: `python bench/designs/run_matrix.py --repeats {args.repeats} --timeout {args.timeout:g}`", "",
             f"{good} of {total} runs certified with the right answer.", "",
             "| design | parameters | target | certified | mode | checks | qubits | logical gates | two-qubit | depth | median s |",
             "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['design']} | `{json.dumps(r['params'])}` | {r['target']} | {r['certified']}/{r['repeats']} | "
                     f"{r.get('mode', '-')} | {r.get('checks', '-')} | {r.get('qubits', '-')} | {r.get('logical_gates', '-')} | "
                     f"{r.get('two_qubit', '-')} | {r.get('depth', '-')} | {r['seconds_median']:.2f} |")
    bad = [r for r in rows if r["certified"] != r["repeats"]]
    if bad:
        lines += ["", "## Runs that did not certify", ""]
        for r in bad:
            lines.append(f"- {r['design']} `{json.dumps(r['params'])}` on {r['target']}: {r['verdicts']}; {r.get('failures', '')}")
    (out / "designs_matrix.md").write_text("\n".join(lines) + "\n")
    print(f"{good}/{total} certified; wrote {out / 'designs_matrix.md'}")


if __name__ == "__main__":
    main()
