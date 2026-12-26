"""Oracle cover study: does cube-cover minimization make phase oracles cheaper?

Runs a fixed, seeded family of Boolean functions through every oracle variant in
``qtm_synth.optimize.oracle`` and writes examples/out/oracle_cover_study.{json,md}.

    python examples/oracle_cover_study.py

Two-qubit counts are after transpile(basis rz/sx/x/cx, optimization_level=2,
seed_transpiler=7, qubits_initially_zero=False, no coupling map).  Every variant is checked (XOR truth table, QCEC vs
the minterm baseline, QCEC on the bit-flip form, exact unitary); failures are reported.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

from qtm_synth.optimize import cubecover as cc
from qtm_synth.optimize import oracle as orc

OUT = Path(__file__).resolve().parent / "out"


def family() -> list[tuple[str, int, list[int], list[int]]]:
    """(name, n, on_set, dc_set) for every function in the study."""
    fs: list[tuple[str, int, list[int], list[int]]] = []
    rng = random.Random(2026)
    for n in (3, 4, 5, 6):
        for d in (0.1, 0.25, 0.5, 0.75):
            for s in range(2):
                on = [m for m in range(1 << n) if rng.random() < d]
                if not on or len(on) == 1 << n:
                    on = [0] if not on else on[1:]
                fs.append((f"random d={d} s={s}", n, on, []))
    w = lambda m: bin(m).count("1")  # noqa: E731
    for n in (3, 4, 5, 6):
        fs.append((f"parity n={n}", n, [m for m in range(1 << n) if w(m) % 2], []))
        fs.append((f"threshold weight>={(n + 1) // 2}", n,
                   [m for m in range(1 << n) if w(m) >= (n + 1) // 2], []))
    for n, k in ((4, 5), (5, 11), (6, 23), (6, 32)):
        fs.append((f"x<{k}", n, list(range(k)), []))
    for n, a, L in ((4, 4, 8), (5, 6, 8), (6, 16, 16), (6, 9, 12)):
        fs.append((f"block [{a},{a + L})", n, list(range(a, a + L)), []))
    fs.append(("subcube x0 & ~x2", 4, [m for m in range(16) if m & 1 and not m & 4], []))
    # Don't cares from unreachable states: the register only ever holds 0..R-1.
    for n, k, R in ((4, 5, 10), (5, 11, 20), (6, 23, 40)):
        fs.append((f"x<{k} on domain [0,{R})", n, list(range(k)), list(range(R, 1 << n))))
    for n, R in ((5, 20), (6, 40), (6, 24)):
        on = [m for m in range(R) if rng.random() < 0.4]
        fs.append((f"random d=0.4 on domain [0,{R})", n, on, list(range(R, 1 << n))))
    return fs


def run_one(name: str, n: int, on: list[int], dc: list[int]) -> dict:
    t0 = time.perf_counter()
    row: dict = {"name": name, "n": n, "on": len(on), "dc": len(dc)}
    cov = cc.minimize(on, n, dc)
    row["sop"] = {"cubes": cov.cost, "method": cov.method, "certified_optimal": cov.certified_optimal,
                  "solver": cov.meta.get("solver"), "topospine_findings": cov.meta["topospine_findings"]}
    eh = [c for c in cov.meta.get("topospine_claims", []) if c.get("solver") == "espresso_horn_minimize"]
    if not eh:
        row["topospine_espresso_horn"] = "not run"
    elif not eh[0]["verified"]:
        row["topospine_espresso_horn"] = "wrong cover"
    elif eh[0].get("certificate_contradicted"):
        row["topospine_espresso_horn"] = "false certificate"
    elif eh[0]["certified_optimal"]:
        row["topospine_espresso_horn"] = "certified, confirmed"
    else:
        row["topospine_espresso_horn"] = "not certified"
    target = on
    if dc:
        # The oracle may realize any completion that agrees with f on the care set; we use
        # the completion chosen by the minimized cover, and check agreement classically.
        target = [m for m in range(1 << n) if cc.truth_table_or(cov.cubes, n)[m]]
        care_ok = all((m in set(target)) == (m in set(on)) for m in range(1 << n) if m not in set(dc))
        row["completion"] = {"on": len(target), "agrees_on_care_set": care_ok}
        row["sop_without_dc"] = cc.minimize(on, n).cost
        _, rep_f = orc.phase_oracle(on, n)
        row["best_two_qubit_without_dc"] = rep_f["two_qubit"]
        row["best_method_without_dc"] = rep_f["method"]
    _, rep = orc.phase_oracle(target, n)
    row["sop_cover_is_disjoint"] = rep["sop_cover_is_disjoint"]
    row["baseline_two_qubit"] = rep["baseline_two_qubit"]
    row["variants"] = {k: {"n_cubes": v.get("n_cubes"), "two_qubit": v.get("two_qubit"),
                           "ok": v.get("ok"),
                           "verdicts": {ck: (cv.get("verdict") or cv.get("ok"))
                                        for ck, cv in v.get("checks", {}).items()
                                        if isinstance(cv, dict)}}
                       for k, v in rep["variants"].items()}
    row["best"] = rep["method"]
    row["best_two_qubit"] = rep["two_qubit"]
    cube_rows = {k: v for k, v in row["variants"].items() if k != "diagonal" and v["ok"]}
    bc = min(cube_rows, key=lambda k: (cube_rows[k]["two_qubit"], orc.METHODS.index(k)))
    row["best_cube_method"], row["best_cube_two_qubit"] = bc, cube_rows[bc]["two_qubit"]
    dsop = row["variants"].get("dsop", {}).get("two_qubit")
    row["dsop_worse_than_baseline"] = dsop is not None and dsop > rep["baseline_two_qubit"]
    row["all_checks_ok"] = all(v["ok"] for v in row["variants"].values())
    row["seconds"] = round(time.perf_counter() - t0, 2)
    return row


def to_markdown(rows: list[dict], meta: dict) -> str:
    cols = list(orc.METHODS)
    L = ["# Oracle cover study", "",
         f"Generated by `examples/oracle_cover_study.py`. {meta['transpile']}. "
         f"TopoSpine: {meta['topospine']}.", "",
         "Each cell is cubes/two-qubit gates (diagonal: two-qubit gates only). "
         "`cert` = SOP minimum certified (cube count equals an independently proved minimum). "
         "`TopoSpine` = what espresso_horn_minimize claimed, after re-verification. "
         "`red.` = reduction of the best variant versus the minterm baseline.", "",
         "| function | n | ON | SOP cubes | cert | TopoSpine | disjoint | " + " | ".join(cols)
         + " | best | red. | best cube-based | checks |",
         "|" + "---|" * (len(cols) + 11)]
    for r in rows:
        cells = []
        for c in cols:
            v = r["variants"].get(c, {})
            if v.get("two_qubit") is None:
                cells.append("fail")
            elif c == "diagonal":
                cells.append(f"{v['two_qubit']}")
            else:
                cells.append(f"{v['n_cubes']}/{v['two_qubit']}" + ("" if v["ok"] else " FAIL"))
        b = r["baseline_two_qubit"]
        red = f"{100 * (b - r['best_two_qubit']) / b:.0f}%" if b else "n/a"
        name = r["name"] + (f" (DC {r['dc']})" if r["dc"] else "")
        L.append(f"| {name} | {r['n']} | {r['on']} | {r['sop']['cubes']} | "
                 f"{'yes' if r['sop']['certified_optimal'] else 'no'} | "
                 f"{r['topospine_espresso_horn']} | "
                 f"{'yes' if r['sop_cover_is_disjoint'] else 'no'} | " + " | ".join(cells)
                 + f" | {r['best']} {r['best_two_qubit']} | {red} | "
                 f"{r['best_cube_method']} {r['best_cube_two_qubit']} | "
                 f"{'all pass' if r['all_checks_ok'] else 'FAILURES'} |")
    s = meta["summary"]
    L += ["", "## Summary (computed from the rows above)", ""]
    L += [f"- {k}: {v}" for k, v in s.items()]
    dcr = [r for r in rows if r["dc"]]
    if dcr:
        L += ["", "## Don't cares from unreachable states", "",
              "| function | SOP cubes with DC | without DC | best 2q with DC | without DC | completion agrees on care set |",
              "|---|---|---|---|---|---|"]
        for r in dcr:
            L.append(f"| {r['name']} | {r['sop']['cubes']} | {r['sop_without_dc']} | "
                     f"{r['best_two_qubit']} ({r['best']}) | {r['best_two_qubit_without_dc']} "
                     f"({r['best_method_without_dc']}) | {r['completion']['agrees_on_care_set']} |")
    finds = [(r["name"], r["n"], f) for r in rows for f in r["sop"]["topospine_findings"]]
    L += ["", "## TopoSpine outputs that failed re-verification", ""]
    L += [f"- {nm} (n={n}): {f}" for nm, n, f in finds] or ["- none"]
    return "\n".join(L) + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    t0 = time.perf_counter()
    for name, n, on, dc in family():
        r = run_one(name, n, on, dc)
        rows.append(r)
        print(f"{name:32s} n={n} ON={len(on):3d} best={r['best']:8s} {r['best_two_qubit']:5d} "
              f"base={r['baseline_two_qubit']:5d} ok={r['all_checks_ok']} {r['seconds']}s", flush=True)
    nd = [r for r in rows if not r["dc"]]
    summary = {
        "functions": len(rows),
        "functions with every variant passing every check": sum(r["all_checks_ok"] for r in rows),
        "best variant counts": {m: sum(r["best"] == m for r in rows) for m in orc.METHODS
                                if any(r["best"] == m for r in rows)},
        "best cube-based variant counts": {m: sum(r["best_cube_method"] == m for r in rows)
                                           for m in orc.METHODS
                                           if any(r["best_cube_method"] == m for r in rows)},
        "functions where dsop (minimized cover made disjoint) is worse than baseline":
            sum(r["dsop_worse_than_baseline"] for r in rows),
        "functions where the minimum SOP cover was already disjoint (no DC)":
            sum(r["sop_cover_is_disjoint"] for r in nd),
        "functions with SOP minimum certified": sum(bool(r["sop"]["certified_optimal"]) for r in rows),
        "functions with a TopoSpine output rejected or contradicted":
            sum(bool(r["sop"]["topospine_findings"]) for r in rows),
        "espresso_horn_minimize outcomes": {k: sum(r["topospine_espresso_horn"] == k for r in rows)
                                            for k in sorted({r["topospine_espresso_horn"] for r in rows})},
        "wall seconds": round(time.perf_counter() - t0, 1),
    }
    meta = {"transpile": "two-qubit counts after transpile(basis rz,sx,x,cx; optimization_level 2; "
                         "seed_transpiler 7; qubits_initially_zero False; no coupling map)",
            "topospine": cc.topospine_info(), "python": sys.version.split()[0],
            "summary": summary}
    (OUT / "oracle_cover_study.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1))
    (OUT / "oracle_cover_study.md").write_text(to_markdown(rows, meta))
    print(json.dumps(summary, indent=1))
    return 0 if summary["functions with every variant passing every check"] == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
