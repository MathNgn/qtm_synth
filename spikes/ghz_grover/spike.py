"""Three-qubit educational examples only. No generated code execution."""
import json
import re
from pathlib import Path
from time import perf_counter

from mqt import qcec
from qiskit import QuantumCircuit, qasm3, transpile
from qiskit.transpiler import CouplingMap
from qiskit_aer import AerSimulator

SEED = 19
SHOTS = 4096
BASIS = ["cx", "rz", "sx", "x"]
EXAMPLES = ["3-qubit GHZ state", "Grover search for |101> on 3 qubits"]


def parse_intent(english):
    # Stub: an LLM may propose this JSON, never program text.
    s = english.strip().lower()
    if s == "3-qubit ghz state":
        return {"kind": "ghz", "width": 3}
    if m := re.fullmatch(r"grover search for \|([01]{3})> on 3 qubits", s):
        return {"kind": "grover", "width": 3, "marked": m[1]}
    raise ValueError("unsupported intent")


def build(intent):
    c = QuantumCircuit(3)
    if intent == {"kind": "ghz", "width": 3}:
        c.h(0)
        c.cx(0, 1)
        c.cx(0, 2)
        return c
    marked = intent.get("marked")
    if (intent != {"kind": "grover", "width": 3, "marked": marked}
            or not isinstance(marked, str) or not re.fullmatch("[01]{3}", marked)):
        raise ValueError("bad intent")
    def reflect(bits):
        zeros = [i for i, b in enumerate(reversed(bits)) if b == "0"]
        for i in zeros:
            c.x(i)
        c.ccz(0, 1, 2)
        for i in zeros:
            c.x(i)
    c.h(range(3))
    for _ in range(2):
        reflect(marked)
        c.h(range(3))
        reflect("000")
        c.h(range(3))
    return c


def topology(name):
    if name == "line":
        return CouplingMap.from_line(4)
    if name != "hex":
        raise ValueError(name)
    # Induced star, three data wires on leaves and a spare hub.
    nodes = [1, 2, 10, 14]
    return CouplingMap([(nodes.index(i), nodes.index(j))
                        for i, j in CouplingMap.from_heavy_hex(3).get_edges()
                        if i in nodes and j in nodes])


def lower(c, target, level):
    return transpile(c, basis_gates=BASIS, coupling_map=topology(target),
                     initial_layout=[0, 1, 2], optimization_level=level,
                     seed_transpiler=SEED)


def mapping(c):
    return c.layout.final_index_layout(filter_ancillas=False)


def verify(original, compiled):
    # Compare on all four wires. Restore output order in a verification copy.
    a, b = QuantumCircuit(4), QuantumCircuit(4)
    a.compose(original, [0, 1, 2], inplace=True)
    b.compose(compiled, inplace=True)
    loc = list(mapping(compiled))
    for i in range(4):
        j = loc.index(i)
        if i != j:
            b.swap(i, loc[i])
            loc[i], loc[j] = i, loc[i]
    return qcec.verify(a, b).equivalence.name


def measured(c):
    m = QuantumCircuit(4, 3)
    m.compose(c, inplace=True)
    m.measure(mapping(c)[:3], range(3))
    return m


def simulate(c):
    return AerSimulator(max_parallel_threads=1).run(
        measured(c), shots=SHOTS, seed_simulator=SEED).result().get_counts()


def t_count(c):
    ops = transpile(c, basis_gates=["h", "x", "cx", "t", "tdg"],
                    optimization_level=0, seed_transpiler=SEED).count_ops()
    return ops.get("t", 0) + ops.get("tdg", 0)


def emit(c, path):
    path.write_text(qasm3.dumps(measured(c)))


def pipeline(prompt, target, level, out):
    ms = {}
    def run(fn, *args):
        t = perf_counter()
        value = fn(*args)
        ms[fn.__name__] = round((perf_counter()-t)*1000, 3)
        return value
    intent = run(parse_intent, prompt)
    original = run(build, intent)
    tc = run(t_count, original)
    c = run(lower, original, target, level)
    status = run(verify, original, c)
    if status not in ("equivalent", "equivalent_up_to_global_phase"):
        raise RuntimeError(status)
    counts = run(simulate, c)
    stem = out / f"{intent['kind']}-{target}-{level}"
    run(emit, c, stem.with_suffix(".qasm"))
    metrics = dict(intent=intent, target=target, level=level, logical=3,
                   physical=c.num_qubits, mapping=mapping(c), depth=c.depth(),
                   cx=c.count_ops().get("cx", 0), logical_t_or_tdg=tc,
                   qcec=status, counts=counts, ms=ms)
    stem.with_suffix(".json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    out = Path("results")
    out.mkdir(exist_ok=True)
    for prompt in EXAMPLES:
        for target in ("line", "hex"):
            for level in (0, 3):
                print(json.dumps(pipeline(prompt, target, level, out)))
