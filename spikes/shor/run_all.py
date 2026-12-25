"""Sweep N=15 over all valid bases (+ optional N=21 permutation fallback); writes out/*.json, out/*.qasm."""
import json, sys, time
from shor_spike.shor import run_pipeline, valid_bases
rows = []
for a in valid_bases(15):
    t0 = time.perf_counter()
    rec = run_pipeline({"algorithm": "shor", "N": 15, "a": a, "level": "logical"}, outdir="out")
    rec["total_s"] = time.perf_counter() - t0
    rows.append(rec); print("N=15 a=%d done %.1fs" % (a, rec["total_s"]), flush=True)
if "--perm21" in sys.argv:
    rec = run_pipeline({"algorithm": "shor", "N": 21, "a": 2, "backend": "permutation"},
                       targets=("line",), opts=(1, 3), noisy=False, outdir="out")
    rows.append(rec)
json.dump(rows, open("out/summary.json", "w"), indent=1, default=str)
