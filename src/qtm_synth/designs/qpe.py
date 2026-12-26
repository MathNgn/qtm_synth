"""Quantum Phase Estimation (QPE) for a single-qubit phase unitary on |1>.

Bit order convention:
    The circuit has two named registers: ``count`` (``precision`` qubits,
    indices ``0 .. precision - 1``) followed by ``target`` (1 qubit, index
    ``precision``).  ``readout(params)`` returns ``[0, 1, ..., precision - 1]``
    so that counting qubit ``b`` becomes classical bit ``b`` (weight 2^b).
    In Qiskit measurement bit strings (classical bit 0 rightmost), reading the
    string as a base-2 integer ``k = int(bitstring, 2)`` directly estimates the
    eigenphase as ``k / 2**precision``.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector

NAME = "qpe"
ALIASES = (
    "phase estimation",
    "quantum phase estimation",
    "phase-estimation",
    "phase_estimation",
)
SUMMARY = "Estimate the eigenphase phi in [0, 1) of a single-qubit phase gate on |1>."

_UNITARY_PHASES: dict[str, float] = {
    "t": 0.125,  # 1/8  -> diag(1, exp(i * pi / 4))
    "s": 0.25,   # 1/4  -> diag(1, i)
    "z": 0.5,    # 1/2  -> diag(1, -1)
}

PARAMS: dict[str, dict[str, Any]] = {
    "precision": {
        "type": "int",
        "default": 4,
        "min": 1,
        "max": 8,
        "doc": "number of counting qubits",
    },
    "phase": {
        "type": "float",
        "default": 0.3125,
        "min": 0.0,
        "max": 1.0,
        "doc": "eigenphase phi in [0, 1) when unitary='phase' (default 5/16 = 0.3125)",
    },
    "unitary": {
        "type": "str",
        "default": "phase",
        "choices": ["phase", "t", "s", "z"],
        "doc": "single-qubit unitary ('phase' uses 'phase'; 't'=1/8, 's'=1/4, 'z'=1/2)",
    },
}


def validate_params(params: dict[str, Any]) -> None:
    """Validate parameter values and combinations."""
    precision = params["precision"]
    phase = params["phase"]
    unitary = params["unitary"]

    if not math.isfinite(phase):
        raise ValueError(f"parameter 'phase' must be a finite number, got {phase!r}")
    if phase < 0.0 or phase >= 1.0:
        raise ValueError(
            f"parameter 'phase' must lie in the half-open interval [0, 1), got {phase!r}"
        )
    if unitary not in ("phase", "t", "s", "z"):
        raise ValueError(
            f"parameter 'unitary' must be one of 'phase', 't', 's', 'z', got {unitary!r}"
        )
    if precision < 1 or precision > 8:
        raise ValueError(
            f"parameter 'precision' must be between 1 and 8, got {precision!r}"
        )


def effective_phase(params: dict[str, Any]) -> float:
    """Return the eigenphase phi in [0, 1) determined by params."""
    unitary = params.get("unitary", "phase")
    if unitary == "phase":
        return float(params["phase"])
    return _UNITARY_PHASES[unitary]


def build(params: dict[str, Any]) -> QuantumCircuit:
    """Build the unitary QPE circuit (no measurements or classical bits).

    Controlled-U^{2^(t-1-j)} is applied from counting qubit j to target[0],
    followed by an in-place inverse QFT without trailing SWAP gates.  This
    places bit b (weight 2^b) of the estimated integer k on counting qubit b.
    """
    t = int(params["precision"])
    phi = effective_phase(params)
    unitary = params.get("unitary", "phase")

    counting = QuantumRegister(t, "count")
    target = QuantumRegister(1, "target")
    label = f"qpe_{unitary}_{t}b"
    qc = QuantumCircuit(counting, target, name=label)

    # Prepare target in eigenstate |1> of U = diag(1, exp(2*pi*i*phi)).
    qc.x(target[0])

    # Put counting register into uniform superposition.
    for j in range(t):
        qc.h(counting[j])

    # Controlled-U^{2^r} with r = t - 1 - j on counting[j] so that the
    # swap-free inverse QFT below outputs bit b (weight 2^b) on counting[b].
    for j in range(t):
        power = 1 << (t - 1 - j)
        frac = (phi * power) % 1.0
        angle = 2.0 * math.pi * frac
        if abs(angle) > 1e-15:
            qc.cp(angle, counting[j], target[0])

    # Inverse QFT (swap-free, matching the power assignment above).
    for j in range(t):
        for m in range(j):
            qc.cp(-math.pi / (1 << (j - m)), counting[m], counting[j])
        qc.h(counting[j])

    return qc


def readout(params: dict[str, Any]) -> list[int]:
    """Return counting qubit indices in LSB-to-MSB order: [0, 1, ..., t-1].

    Entry b becomes classical bit b (weight 2^b), so Qiskit bit string
    ``bits`` decodes directly to integer ``k = int(bits, 2)`` with
    ``phi ~ k / 2**precision``.
    """
    return list(range(int(params["precision"])))


def _exact_amplitudes(precision: int, phi: float) -> np.ndarray:
    """Closed-form QPE counting-register amplitudes 1/2^t * sum_j exp(2*pi*i*j*(phi - k/2^t))."""
    n_states = 1 << precision
    j = np.arange(n_states, dtype=np.float64)[:, None]  # (2^t, 1)
    k = np.arange(n_states, dtype=np.float64)[None, :]  # (1, 2^t)
    phases = np.exp(2j * np.pi * j * (phi - k / n_states))
    return np.sum(phases, axis=0) / n_states


def _exact_distribution(precision: int, phi: float) -> np.ndarray:
    """Closed-form QPE outcome probabilities |1/2^t * sum_j exp(2*pi*i*j*(phi - k/2^t))|^2."""
    return np.abs(_exact_amplitudes(precision, phi)) ** 2


def _circular_distance(a: float, b: float) -> float:
    diff = abs(a - b) % 1.0
    return min(diff, 1.0 - diff)


def reference_check(params: dict[str, Any], circuit: QuantumCircuit) -> dict[str, Any]:
    """Compare full output statevector (up to global phase) and counting marginal against closed form."""
    t = int(params["precision"])
    phi = effective_phase(params)
    n_states = 1 << t

    expected_width = t + 1
    if circuit.num_qubits != expected_width:
        return {
            "ok": False,
            "checks": [
                {
                    "name": "circuit width matches precision + 1",
                    "ok": False,
                    "detail": f"expected {expected_width} qubits, got {circuit.num_qubits}",
                }
            ],
        }

    ref_amps = _exact_amplitudes(t, phi)
    ref_probs = np.abs(ref_amps) ** 2
    # In Qiskit little-endian ordering, target[0] is qubit t (weight 2^t),
    # so |k>_count |1>_target occupies indices [2^t .. 2^(t+1) - 1].
    ref_state = np.concatenate([np.zeros(n_states, dtype=complex), ref_amps])

    sv = Statevector.from_instruction(circuit)
    got_state = sv.data
    got_probs = sv.probabilities(qargs=readout(params))

    overlap = complex(np.vdot(ref_state, got_state))
    abs_overlap = abs(overlap)
    infidelity = max(0.0, 1.0 - abs_overlap)
    phase = overlap / abs_overlap if abs_overlap > 0.0 else 1.0
    max_amp_err = float(np.max(np.abs(got_state - phase * ref_state)))
    state_ok = bool(infidelity < 1e-9 and max_amp_err < 1e-9)

    max_err = float(np.max(np.abs(got_probs - ref_probs)))
    dist_ok = bool(max_err < 1e-9)

    peak_k = int(np.argmax(got_probs))
    distances = np.array([_circular_distance(k / n_states, phi) for k in range(n_states)])
    min_dist = float(np.min(distances))
    nearest_ks = [k for k in range(n_states) if abs(distances[k] - min_dist) < 1e-12]
    peak_ok = bool(peak_k in nearest_ks)

    checks = [
        {
            "name": "full output state (counting tensor target |1>) matches closed-form amplitudes up to global phase",
            "ok": state_ok,
            "detail": (
                f"1 - |overlap| = {infidelity:.3e}, max |amp_got - e^(i*g)*amp_ref| = {max_amp_err:.3e} (tol 1e-9)"
            ),
        },
        {
            "name": "counting-register measurement distribution matches closed form",
            "ok": dist_ok,
            "detail": f"max |p_got - p_ref| = {max_err:.3e} (tol 1e-9)",
        },
        {
            "name": "peak measurement outcome is nearest t-bit fraction to phi",
            "ok": peak_ok,
            "detail": (
                f"peak k={peak_k} ({peak_k}/{n_states}={peak_k / n_states:.6f}, "
                f"p={got_probs[peak_k]:.6f}), nearest={nearest_ks}, phi={phi:.6f}"
            ),
        },
    ]
    return {"ok": state_ok and dist_ok and peak_ok, "checks": checks}


def interpret(params: dict[str, Any], counts: dict[str, int]) -> dict[str, Any]:
    """Interpret Qiskit measurement counts as a phase estimate k / 2^precision."""
    t = int(params["precision"])
    phi = effective_phase(params)
    n_states = 1 << t

    if not counts:
        return {
            "ok": False,
            "answer": {"k": None, "estimate": None, "target_phase": phi, "error": None},
            "detail": "no measurement counts provided",
        }

    total = sum(counts.values())
    best_bits, best_count = max(counts.items(), key=lambda kv: (kv[1], -int(kv[0], 2)))
    k = int(best_bits, 2)
    est = k / n_states
    err = _circular_distance(est, phi)
    bound = 1.0 / n_states
    ok = bool(err <= bound + 1e-12)

    return {
        "ok": ok,
        "answer": {
            "k": k,
            "estimate": est,
            "target_phase": phi,
            "error": err,
        },
        "detail": (
            f"most frequent outcome {best_bits} (k={k}, {best_count}/{total} shots): "
            f"phi_hat = {k}/{n_states} = {est:.6f}, target phi = {phi:.6f}, "
            f"circular error = {err:.6f} (bound 1/{n_states} = {bound:.6f})"
        ),
    }
