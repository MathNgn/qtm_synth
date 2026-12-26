"""Tests for the Grover design."""

from __future__ import annotations

import pytest
from qiskit import QuantumCircuit, transpile

from qtm_synth.designs import get_design
from qtm_synth.intent import Intent, IntentError, validate

g = get_design("grover")


def _params(**kw) -> dict:
    return Intent.from_dict({"design": "grover", "params": kw}).params


def test_registered_and_aliases():
    assert g.NAME == "grover"
    assert get_design("amplitude amplification") is g


def test_defaults_are_concrete_and_round_trip():
    it = Intent.from_dict({"design": "grover"})
    assert it.params == {"n": 3, "marked": ["111"], "iterations": 2, "oracle": "auto"}
    assert validate(it) == it
    it2 = Intent.from_dict({"design": "grover", "params": {"n": 4, "marked": [5, "1111"]}})
    assert it2.params["marked"] == ["0101", "1111"]
    assert validate(it2) == it2


@pytest.mark.parametrize("kw", [
    {},
    {"n": 2, "marked": ["10"]},
    {"n": 4, "marked": ["0101", "1111"]},
    {"n": 5, "marked": [1, 2, 3, 5, 7, 11, 13]},
    {"n": 6, "marked": list(range(8))},
    {"n": 3, "marked": ["001"], "oracle": "minterm"},
    {"n": 4, "marked": ["0011", "0111"], "oracle": "cover"},
    {"n": 3, "marked": ["011"], "iterations": 1},
])
def test_build_matches_closed_form(kw):
    p = _params(**kw)
    qc = g.build(p)
    assert qc.num_clbits == 0
    assert not any(i.operation.name in ("measure", "reset") for i in qc.data)
    r = g.reference_check(p, qc)
    assert r["ok"], r
    assert qc.metadata["oracle_checked"] is True


def test_n8_default_builds_and_checks():
    p = _params(n=8, marked=[3])
    qc = g.build(p)
    assert p["iterations"] == 12
    assert g.reference_check(p, qc)["ok"]


def test_mutation_wrong_marked_state_fails_reference():
    p = _params(n=3, marked=["101"])
    wrong = g.build(_params(n=3, marked=["100"]))
    r = g.reference_check(p, wrong)
    assert not r["ok"]


def test_mutation_wrong_iterations_fails_reference():
    p = _params(n=4, marked=["0110"])
    wrong = g.build(dict(p, iterations=p["iterations"] - 1))
    assert not g.reference_check(p, wrong)["ok"]


def test_lowers_to_basis_and_simulates():
    from qiskit_aer import AerSimulator

    p = _params(n=3, marked=["110"])
    qc = g.build(p)
    m = QuantumCircuit(qc.num_qubits, len(g.readout(p)))
    m.compose(qc, inplace=True)
    m.measure(g.readout(p), range(len(g.readout(p))))
    t = transpile(m, basis_gates=["rz", "sx", "x", "cx", "measure"], seed_transpiler=7)
    sim = AerSimulator(max_parallel_threads=1, seed_simulator=7)
    counts = sim.run(t, shots=2000).result().get_counts()
    out = g.interpret(p, counts)
    assert out["ok"], out
    assert out["answer"]["found"] == ["110"]


def test_interpret_rejects_bad_counts():
    p = _params(n=3, marked=["110"])
    assert not g.interpret(p, {"000": 1000, "110": 1000})["ok"]


@pytest.mark.parametrize("kw", [{"marked": ["11"]},
                                {"marked": [8]}, {"oracle": "magic"},
                                {"n": 2, "marked": ["00", "01", "10", "11"]}, {"n": 9}])
def test_bad_params_rejected(kw):
    with pytest.raises(IntentError):
        Intent.from_dict({"design": "grover", "params": kw})


def test_diagonal_oracle_exports_to_qasm3():
    from qiskit import qasm3

    p = _params(n=4, marked=["0101", "1111"], oracle="diagonal")
    qc = g.build(p)
    assert qc.metadata["oracle_method"] == "diagonal"
    assert "OPENQASM 3" in qasm3.dumps(qc)
    assert g.reference_check(p, qc)["ok"]
