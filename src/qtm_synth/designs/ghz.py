"""GHZ state.  The smallest design; it is also the template for new ones."""

from __future__ import annotations

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

NAME = "ghz"
ALIASES = ("cat", "cat state", "greenberger-horne-zeilinger")
SUMMARY = "Prepare the n-qubit GHZ state (|0...0> + |1...1>)/sqrt(2)."
PARAMS = {
    "n": {"type": "int", "default": 3, "min": 2, "max": 20, "doc": "number of qubits"},
}


def build(params: dict) -> QuantumCircuit:
    n = params["n"]
    c = QuantumCircuit(n, name=f"ghz_{n}")
    c.h(0)
    for i in range(n - 1):
        c.cx(i, i + 1)
    return c


def readout(params: dict) -> list[int]:
    return list(range(params["n"]))


def reference_check(params: dict, circuit: QuantumCircuit) -> dict:
    # Reference written down by hand, not derived from build().
    n = params["n"]
    want = np.zeros(2**n, dtype=complex)
    want[0] = want[-1] = 1 / np.sqrt(2)
    got = Statevector.from_instruction(circuit).data
    overlap = abs(np.vdot(want, got))
    ok = bool(abs(overlap - 1.0) < 1e-9)
    return {
        "ok": ok,
        "checks": [{"name": "statevector equals (|0..0>+|1..1>)/sqrt(2)", "ok": ok,
                    "detail": f"|overlap| = {overlap:.12f}"}],
    }


def interpret(params: dict, counts: dict[str, int]) -> dict:
    n = params["n"]
    total = sum(counts.values())
    good = counts.get("0" * n, 0) + counts.get("1" * n, 0)
    return {
        "ok": good == total,
        "answer": {"all_zeros": counts.get("0" * n, 0), "all_ones": counts.get("1" * n, 0)},
        "detail": f"{good}/{total} shots landed on all-zeros or all-ones",
    }
