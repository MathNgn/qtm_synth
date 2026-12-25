import sys, collections, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spike import build, lower, parse_intent, mapping
from qiskit import QuantumCircuit
from mqt import qcec
def prep(original, compiled):
    a, b = QuantumCircuit(4), QuantumCircuit(4)
    a.compose(original, [0, 1, 2], inplace=True)
    b.compose(compiled, inplace=True)
    loc = list(mapping(compiled))
    for i in range(4):
        j = loc.index(i)
        if i != j:
            b.swap(i, loc[i]); loc[i], loc[j] = i, loc[i]
    return a, b
MODES = {"default": {}, "sequential": dict(parallel=False), "no_zx": dict(run_zx_checker=False),
         "alt_only": dict(run_zx_checker=False, run_simulation_checker=False, run_construction_checker=False)}
def test_modes():
    out = collections.Counter()
    for p in ["Prepare a 3-qubit GHZ state", "Grover search for |101> on 3 qubits"]:
        try: o = build(parse_intent(p))
        except Exception: continue
        for t in ("hex", "line"):
            for lvl in (0, 3):
                a, b = prep(o, lower(o, t, lvl))
                for m, kw in MODES.items():
                    r = qcec.verify(a, b, **kw)
                    out[f"{m}|{r.equivalence.name}"] += 1
                    if r.equivalence.name == "no_information":
                        out[f"DETAIL {m} {p[:6]} {t} {lvl}"] += 1
    with open("/tmp/flake_out.jsonl", "a") as f: f.write(json.dumps(out) + "\n")
