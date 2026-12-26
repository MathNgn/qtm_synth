"""Tests for the Shor design module (modular arithmetic + order finding)."""

from __future__ import annotations

import math
import random

import pytest
from qiskit import QuantumCircuit

from qtm_synth.designs import get_design
from qtm_synth.designs._modarith import mmd_gates, mult_permutation, nbits
from qtm_synth.intent import Intent, IntentError

S = get_design("shor")
BASES_15 = [a for a in range(2, 15) if math.gcd(a, 15) == 1]


def _p(**kw) -> dict:
    return S.resolve_params(kw)


def _drop_one(qc: QuantumCircuit, names: tuple[str, ...]) -> QuantumCircuit:
    """Copy of qc with the middle gate among `names` removed."""
    idx = [i for i, ins in enumerate(qc.data) if ins.operation.name in names]
    bad = qc.copy_empty_like()
    skip = idx[len(idx) // 2]
    for i, ins in enumerate(qc.data):
        if i != skip:
            bad.append(ins)
    return bad


def test_registry_aliases_and_resolve():
    assert get_design("factor") is S and get_design("order finding") is S
    p = _p(N=15)
    assert (p["a"], p["precision"], p["arith"]) == (7, 8, "permutation")
    assert _p(N=21)["a"] == 2  # 7 divides 21, so the smallest coprime base is used
    assert _p(N=15, arith="qft_adder")["precision"] == 4


@pytest.mark.parametrize("params, words", [
    ({"N": 16}, "even"), ({"N": 17}, "prime"), ({"N": 25}, "power of the prime 5"),
    ({"N": 27}, "power of the prime 3"), ({"N": 15, "a": 3}, "gcd(3, 15) = 3 is already a factor"),
    ({"N": 21, "a": 14}, "gcd(14, 21) = 7"), ({"N": 15, "a": 15}, "2 <= a < N"),
])
def test_validate_params_messages(params, words):
    with pytest.raises(IntentError, match=None) as e:
        Intent.from_dict({"design": "shor", "params": params})
    assert words in str(e.value)


def test_build_is_unitary_and_blocks_compose():
    for prm in (_p(N=15), _p(N=15, arith="qft_adder"), _p(N=21, component="modexp", precision=3)):
        qc = S.build(prm)
        assert qc.num_clbits == 0 and not any(i.operation.name in ("measure", "reset") for i in qc.data)
        assert qc.num_qubits == S.width(prm)
        comp = QuantumCircuit(*qc.qregs)
        for _, b in S.blocks(prm):
            assert b.num_qubits == qc.num_qubits
            comp.compose(b, inplace=True)
        assert comp == qc


def test_mmd_synthesis_is_the_permutation_for_every_small_N():
    """Classical gate trace (no simulator) for every odd composite non-prime-power N < 64."""
    rng = random.Random(7)
    Ns = [N for N in range(15, 64, 2) if not S._is_prime(N) and S._prime_power_base(N) is None]
    for N in Ns:
        a = rng.choice([c for c in range(2, N) if math.gcd(c, N) == 1])
        n, want = nbits(N), mult_permutation(a, N)
        gates = mmd_gates(want, n)
        for x in range(2**n):
            v = x
            for ctrls, tgt in gates:
                if all((v >> q) & 1 for q in ctrls):
                    v ^= 1 << tgt
            assert v == want[x], (N, a, x)


@pytest.mark.parametrize("a", BASES_15)
def test_order_finding_reference_n15_every_base(a):
    prm = _p(N=15, a=a)
    r = S.reference_check(prm, S.build(prm))
    assert r["ok"], r


def test_order_finding_reference_n15_qft_adder():
    prm = _p(N=15, arith="qft_adder")
    r = S.reference_check(prm, S.build(prm))
    assert r["ok"], r


@pytest.mark.parametrize("arith", ["permutation", "qft_adder"])
def test_modmul_blocks_n15(arith):
    for k in (0, 1):  # a=7: multipliers 7 and 4; higher powers are 1
        prm = _p(N=15, component="modmul", k=k, arith=arith)
        r = S.reference_check(prm, S.build(prm))
        assert r["ok"], (k, r)


@pytest.mark.parametrize("arith", ["permutation", "qft_adder"])
@pytest.mark.parametrize("k", [0, 1, 2])
def test_modmul_blocks_n21(arith, k):
    prm = _p(N=21, component="modmul", k=k, arith=arith)  # multipliers 2, 4, 16 mod 21
    r = S.reference_check(prm, S.build(prm))
    assert r["ok"], r


def test_modexp_reference_n15():
    prm = _p(N=15, component="modexp", precision=3)
    assert S.reference_check(prm, S.build(prm))["ok"]


@pytest.mark.parametrize("arith, gate", [("permutation", ("mcx", "ccx")), ("qft_adder", ("cp",))])
def test_corrupted_multiplier_fails(arith, gate):
    prm = _p(N=15, component="modmul", arith=arith)
    bad = _drop_one(S.build(prm), gate)
    assert not S.reference_check(prm, bad)["ok"]
    # a correct multiplier by the wrong constant must fail too
    wrong = S.build(_p(N=15, a=2, component="modmul", arith=arith))
    assert not S.reference_check(prm, wrong)["ok"]


def test_corrupted_order_finding_fails():
    prm = _p(N=15)
    qc = S.build(prm)
    # Order finding is checked on its real input (work register = 1). The first multiplier (by 7)
    # only ever sees x = 1, so most of its gates are don't-cares there: dropping e.g. gate 9 still
    # gives the correct order-finding output (measured with /tmp/t_drop.py). Drop a gate that matters.
    arith = [i for i, ins in enumerate(qc.data) if ins.operation.name in ("mcx", "ccx")]
    bad = qc.copy_empty_like()
    for i, ins in enumerate(qc.data):
        if i != arith[-1]:
            bad.append(ins)
    assert not S.reference_check(prm, bad)["ok"]
    # With r = 4 = 2^2 only two counting qubits are entangled with x; the other six are in a
    # product state and every inverse-QFT cp touching them acts as identity on this input. Of the
    # 28 cp gates, dropping only the one on counting qubits 6 and 7 changes the output state
    # (measured with /tmp/t_dropcp.py); the full-state check catches it.
    i_cp = next(i for i, ins in enumerate(qc.data) if ins.operation.name == "cp"
                and {qc.find_bit(b).index for b in ins.qubits} == {6, 7})
    bad = qc.copy_empty_like()
    for i, ins in enumerate(qc.data):
        if i != i_cp:
            bad.append(ins)
    res = S.reference_check(prm, bad)
    assert not res["ok"]
    assert any(c["name"].startswith("full output state") and not c["ok"] for c in res["checks"])


def _counts(prm: dict, shots: int = 2000) -> dict[str, int]:
    from qiskit import transpile
    from qiskit_aer import AerSimulator

    qc = S.build(prm)
    ro = S.readout(prm)
    m = QuantumCircuit(qc.num_qubits, len(ro))
    m.compose(qc, inplace=True)
    m.measure(ro, list(range(len(ro))))
    sim = AerSimulator(max_parallel_threads=1, seed_simulator=7)
    return sim.run(transpile(m, sim, seed_transpiler=7), shots=shots).result().get_counts()


def test_interpret_recovers_3_times_5():
    prm = _p(N=15)
    out = S.interpret(prm, _counts(prm))
    assert out["ok"] and out["answer"]["factors"] == [3, 5] and out["answer"]["order"] == 4
    assert 0.5 < out["answer"]["success_fraction"] <= 1.0


def test_interpret_rejects_uninformative_counts():
    prm = _p(N=15)
    out = S.interpret(prm, {"00000000": 100})
    assert not out["ok"] and out["answer"]["success_fraction"] == 0.0


@pytest.mark.slow
def test_interpret_recovers_3_times_7():
    prm = _p(N=21)
    out = S.interpret(prm, _counts(prm))
    assert out["ok"] and out["answer"]["factors"] == [3, 7] and out["answer"]["order"] == 6
