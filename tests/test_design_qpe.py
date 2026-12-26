"""Tests for the Quantum Phase Estimation (QPE) design module."""

from __future__ import annotations

import math

import pytest
from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import CPhaseGate
from qiskit_aer import AerSimulator

from qtm_synth.designs import all_designs, get_design
from qtm_synth.designs import qpe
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
    assert "qpe" in reg
    for alias in ("qpe", "phase estimation", "quantum phase estimation", "phase-estimation"):
        assert get_design(alias) is qpe


def test_default_params_unitary_and_reference_check() -> None:
    intent = Intent.from_dict({"design": "qpe"})
    assert intent.design == "qpe"
    assert intent.params["precision"] == 4
    assert intent.params["phase"] == 0.3125
    assert intent.params["unitary"] == "phase"

    qc = qpe.build(intent.params)
    assert qc.num_clbits == 0
    assert qc.num_qubits == 5
    ops = {inst.operation.name for inst in qc.data}
    assert "measure" not in ops
    assert "reset" not in ops

    # Transpiles cleanly to target basis rz/sx/x/cx.
    basis = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=1)
    assert set(basis.count_ops()).issubset({"rz", "sx", "x", "cx"})

    res = qpe.reference_check(intent.params, qc)
    assert res["ok"] is True
    assert all(c["ok"] for c in res["checks"])


def test_default_simulation_and_interpret() -> None:
    intent = Intent.from_dict({"design": "qpe"})
    qc = qpe.build(intent.params)
    counts = _measure_counts(qc, qpe.readout(intent.params), shots=512)
    # 0.3125 = 5/16 = 0101_2 -> deterministic outcome "0101"
    assert counts == {"0101": 512}

    interp = qpe.interpret(intent.params, counts)
    assert interp["ok"] is True
    assert interp["answer"]["k"] == 5
    assert math.isclose(interp["answer"]["estimate"], 0.3125, abs_tol=1e-12)
    assert interp["answer"]["error"] < 1e-12


@pytest.mark.parametrize(
    ("params", "expected_k"),
    [
        ({"precision": 4, "unitary": "t"}, 2),       # 1/8 = 2/16
        ({"precision": 4, "unitary": "s"}, 4),       # 1/4 = 4/16
        ({"precision": 4, "unitary": "z"}, 8),       # 1/2 = 8/16
        ({"precision": 5, "phase": 1.0 / 3.0}, 11),  # 11/32 = 0.34375 nearest to 1/3
        ({"precision": 6, "phase": 0.75}, 48),       # 48/64 = 3/4
        ({"precision": 3, "phase": 0.0}, 0),         # phase = 0
        ({"precision": 3, "phase": 0.9375}, None),   # 15/16 -> halfway between 7/8 and 0
    ],
)
def test_non_default_params(params: dict, expected_k: int | None) -> None:
    intent = Intent.from_dict({"design": "qpe", "params": params})
    qc = qpe.build(intent.params)
    assert qc.num_clbits == 0
    assert "measure" not in qc.count_ops()

    res = qpe.reference_check(intent.params, qc)
    assert res["ok"] is True, res

    counts = _measure_counts(qc, qpe.readout(intent.params), shots=512)
    interp = qpe.interpret(intent.params, counts)
    assert interp["ok"] is True, interp
    if expected_k is not None:
        assert interp["answer"]["k"] == expected_k


def test_corrupted_circuit_extra_gate_fails_reference_check() -> None:
    intent = Intent.from_dict({"design": "qpe"})
    bad = qpe.build(intent.params).copy()
    bad.x(0)
    res = qpe.reference_check(intent.params, bad)
    assert res["ok"] is False


def test_corrupted_circuit_wrong_phase_fails_reference_check() -> None:
    intent = Intent.from_dict({"design": "qpe", "params": {"precision": 4, "phase": 0.3125}})
    wrong_params = dict(intent.params, phase=0.375)
    wrong_circuit = qpe.build(wrong_params)
    res = qpe.reference_check(intent.params, wrong_circuit)
    assert res["ok"] is False


def test_former_survivors_are_caught_by_full_state_check() -> None:
    """Regression tests for the former mutation-testing survivors."""
    # 1. Tiny 1e-6 rad controlled-U angle shift on default dyadic phase.
    p_dyadic = Intent.from_dict({"design": "qpe"}).params
    base = qpe.build(p_dyadic)
    names = [c["name"] for c in qpe.reference_check(p_dyadic, base)["checks"]]
    assert any("full output state" in n and "up to global phase" in n for n in names)
    assert any("measurement distribution" in n for n in names)

    shifted = QuantumCircuit(*base.qregs)
    done = False
    for inst in base.data:
        if not done and inst.operation.name == "cp" and base.find_bit(inst.qubits[1]).index == 4:
            done = True
            shifted.append(CPhaseGate(float(inst.operation.params[0]) + 1e-6), inst.qubits)
        else:
            shifted.append(inst.operation, inst.qubits)
    assert done
    assert qpe.reference_check(p_dyadic, shifted)["ok"] is False

    # 2. Trailing CX from counting to target (corrupts target eigenstate |1>).
    bad_target = base.copy()
    bad_target.cx(0, 4)
    assert qpe.reference_check(p_dyadic, bad_target)["ok"] is False

    # 3. Trailing Z on counting qubit for a non-dyadic phase (flips relative phases).
    p_nd = Intent.from_dict({"design": "qpe", "params": {"precision": 4, "phase": 1.0 / 3.0}}).params
    bad_phase = qpe.build(p_nd).copy()
    bad_phase.z(0)
    assert qpe.reference_check(p_nd, bad_phase)["ok"] is False


@pytest.mark.parametrize(
    "bad_params",
    [
        {"phase": 1.0},
        {"phase": -0.1},
        {"phase": float("nan")},
        {"precision": 0},
        {"precision": 9},
        {"unitary": "y"},
    ],
)
def test_validation_errors_are_english(bad_params: dict) -> None:
    with pytest.raises(IntentError) as exc_info:
        Intent.from_dict({"design": "qpe", "params": bad_params})
    msg = str(exc_info.value)
    assert len(msg) > 10
    assert any(word in msg.lower() for word in ("must", "below", "above", "not one of", "finite"))
