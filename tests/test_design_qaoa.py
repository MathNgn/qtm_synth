"""Tests for the QAOA MaxCut design module."""

from __future__ import annotations

import pytest
from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import RZZGate
from qiskit_aer import AerSimulator

from qtm_synth.designs import all_designs, get_design
from qtm_synth.designs import qaoa
from qtm_synth.intent import Intent, IntentError


def _measure_counts(circuit: QuantumCircuit, readout_qubits: list[int], shots: int = 1024) -> dict[str, int]:
    """Attach measurements matching readout() and sample on a 1-thread AerSimulator."""
    measured = QuantumCircuit(circuit.num_qubits, len(readout_qubits))
    measured.compose(circuit, inplace=True)
    for cbit, qbit in enumerate(readout_qubits):
        measured.measure(qbit, cbit)
    sim = AerSimulator(max_parallel_threads=1)
    tqc = transpile(measured, sim, optimization_level=0)
    return sim.run(tqc, shots=shots, seed_simulator=7).result().get_counts()


def test_registry_and_aliases() -> None:
    reg = all_designs()
    assert "qaoa" in reg
    for alias in ("qaoa", "maxcut", "max-cut", "max cut", "qaoa maxcut"):
        assert get_design(alias) is qaoa


def test_default_params_unitary_and_reference_check() -> None:
    intent = Intent.from_dict({"design": "qaoa"})
    assert intent.design == "qaoa"
    assert intent.params["graph"] == "ring"
    assert intent.params["n"] == 4
    assert intent.params["p"] == 1

    gammas, betas = qaoa.resolve_angles(intent.params)
    assert len(gammas) == 1 and len(betas) == 1
    # Deterministic on repeated calls.
    assert qaoa.resolve_angles(intent.params) == (gammas, betas)

    qc = qaoa.build(intent.params)
    assert qc.num_clbits == 0
    assert qc.num_qubits == 4
    ops = {inst.operation.name for inst in qc.data}
    assert "measure" not in ops
    assert "reset" not in ops

    # Transpiles cleanly to target basis rz/sx/x/cx.
    basis = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=1)
    assert set(basis.count_ops()).issubset({"rz", "sx", "x", "cx"})

    res = qaoa.reference_check(intent.params, qc)
    assert res["ok"] is True, res
    assert all(c["ok"] for c in res["checks"])


def test_default_simulation_and_interpret() -> None:
    intent = Intent.from_dict({"design": "qaoa"})
    qc = qaoa.build(intent.params)
    counts = _measure_counts(qc, qaoa.readout(intent.params), shots=1024)
    interp = qaoa.interpret(intent.params, counts)
    assert interp["ok"] is True, interp
    assert interp["answer"]["max_cut"] == 4
    assert interp["answer"]["best_cut"] == 4
    assert interp["answer"]["optimum_sampled"] is True
    assert interp["answer"]["mean_cut"] > 2.0  # beats random guess (4/2 = 2.0)


@pytest.mark.parametrize(
    ("params", "expected_max_cut"),
    [
        ({"graph": "path", "n": 4, "p": 1}, 3),
        ({"graph": "complete", "n": 4, "p": 1}, 4),
        ({"graph": "star", "n": 5, "p": 1}, 4),
        ({"graph": "ring", "n": 5, "p": 2}, 4),
        ({"graph": "custom", "n": 4, "edges": [[0, 1], [1, 2], [2, 3], [0, 2]]}, 3),
        ({"graph": "ring", "n": 4, "p": 1, "gammas": [0.785398], "betas": [0.392699]}, 4),
    ],
)
def test_non_default_params(params: dict, expected_max_cut: int) -> None:
    intent = Intent.from_dict({"design": "qaoa", "params": params})
    qc = qaoa.build(intent.params)
    assert qc.num_clbits == 0
    assert "measure" not in qc.count_ops()

    res = qaoa.reference_check(intent.params, qc)
    assert res["ok"] is True, res

    counts = _measure_counts(qc, qaoa.readout(intent.params), shots=1024)
    interp = qaoa.interpret(intent.params, counts)
    assert interp["answer"]["max_cut"] == expected_max_cut
    assert interp["ok"] is True, interp


def test_corrupted_circuit_extra_gate_fails_reference_check() -> None:
    intent = Intent.from_dict({"design": "qaoa"})
    bad = qaoa.build(intent.params).copy()
    bad.rx(0.5, 0)
    res = qaoa.reference_check(intent.params, bad)
    assert res["ok"] is False


def test_corrupted_circuit_wrong_angle_fails_reference_check() -> None:
    intent = Intent.from_dict({"design": "qaoa", "params": {"graph": "ring", "n": 4, "p": 1, "gammas": [0.8], "betas": [0.4]}})
    wrong_circuit = qaoa.build(dict(intent.params, gammas=[0.2], betas=[0.4]))
    res = qaoa.reference_check(intent.params, wrong_circuit)
    assert res["ok"] is False


def test_former_survivors_are_caught_by_full_state_check() -> None:
    """Regression tests for the former mutation-testing survivor (trailing phase gate) and tiny angle shifts."""
    params = qaoa.resolve_params(Intent.from_dict({"design": "qaoa"}).params)
    base = qaoa.build(params)
    names = [c["name"] for c in qaoa.reference_check(params, base)["checks"]]
    assert any("full output statevector" in n and "up to global phase" in n for n in names)
    assert any("measurement distribution" in n for n in names)

    # 1. Trailing diagonal Z gate (measurement-equivalent, not statevector-equivalent).
    bad_z = base.copy()
    bad_z.z(0)
    assert qaoa.reference_check(params, bad_z)["ok"] is False

    # 2. Trailing CZ gate.
    bad_cz = base.copy()
    bad_cz.cz(0, 1)
    assert qaoa.reference_check(params, bad_cz)["ok"] is False

    # 3. Tiny 1e-8 rad RZZ angle shift.
    shifted = QuantumCircuit(*base.qregs)
    done = False
    for inst in base.data:
        if not done and inst.operation.name == "rzz":
            done = True
            shifted.append(RZZGate(float(inst.operation.params[0]) + 1e-8), inst.qubits)
        else:
            shifted.append(inst.operation, inst.qubits)
    assert done
    assert qaoa.reference_check(params, shifted)["ok"] is False


@pytest.mark.parametrize(
    "bad_params",
    [
        {"graph": "ring", "n": 2},
        {"graph": "custom", "n": 4, "edges": []},
        {"graph": "custom", "n": 4, "edges": [[0, 0]]},
        {"graph": "custom", "n": 4, "edges": [[0, 4]]},
        {"graph": "custom", "n": 4, "edges": [[0, 1], [1, 0]]},
        {"graph": "custom", "n": 4, "edges": [[0, 1, 2]]},
        {"graph": "ring", "n": 4, "p": 1, "gammas": [0.5]},
        {"graph": "ring", "n": 4, "p": 2, "gammas": [0.5], "betas": [0.5]},
        {"graph": "ring", "n": 4, "p": 1, "gammas": [float("nan")], "betas": [0.3]},
        {"n": 1},
        {"n": 11},
        {"p": 4},
        {"graph": "grid"},
    ],
)
def test_validation_errors_are_english(bad_params: dict) -> None:
    with pytest.raises(IntentError) as exc_info:
        Intent.from_dict({"design": "qaoa", "params": bad_params})
    msg = str(exc_info.value)
    assert len(msg) > 10
    assert any(
        word in msg.lower()
        for word in ("must", "requires", "below", "above", "not one of", "provide", "out of range", "self-loop", "duplicate")
    )
