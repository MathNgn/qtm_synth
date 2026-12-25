import pytest
from qiskit import qasm3
from shor_spike.shor import (build, classical_order, lower, postprocess, simulate, valid_bases,
                             verify, emit_qasm, reference)

N = 15
BASES = valid_bases(N)  # [2, 4, 7, 8, 11, 13, 14]
EXPECTED_R = {2: 4, 4: 2, 7: 4, 8: 4, 11: 2, 13: 4, 14: 2}


def intent(a, **kw):
    return {"algorithm": "shor", "N": N, "a": a, "level": "logical", **kw}


@pytest.mark.parametrize("a", BASES)
def test_order_found_for_each_base(a):
    assert classical_order(a, N) == EXPECTED_R[a]
    qc = build(intent(a))
    res = postprocess(simulate(reference(qc), shots=1024), qc)
    # phases s/r with gcd(s,r)=1 yield r directly: phi(r)/r of the mass (1/2 for r=4, r=2).
    assert res["r_true"] == EXPECTED_R[a]
    assert res["p_order"] > 0.4


@pytest.mark.parametrize("a", [2, 4, 7, 8, 11, 13])
def test_factors_recovered(a):
    qc = build(intent(a))
    res = postprocess(simulate(lower(qc, "line", 3), shots=1024), qc)
    assert [3, 5] in [list(f) for f in res["factors"]]


def test_base_14_cannot_factor():
    # 14 = -1 mod 15: r=2 and a^(r/2) = N-1, so the classical step must fail (textbook bad base).
    qc = build(intent(14))
    assert postprocess(simulate(reference(qc), shots=512), qc)["p_factor"] == 0


@pytest.mark.parametrize("target,opt", [("line", 1), ("line", 3), ("heavyhex", 1), ("heavyhex", 3)])
def test_qcec_equivalence(target, opt):
    qc = build(intent(7))
    assert verify(qc, lower(qc, target, opt))["verdict"] in ("equivalent", "equivalent_up_to_global_phase")


def test_qcec_catches_mutant():
    qc = build(intent(7))
    low = lower(qc, "line", 1)
    low.x(0)  # inject a bug
    assert verify(qc, low)["verdict"] == "not_equivalent"


def test_qasm3_roundtrip():
    qc = build(intent(7))
    low = lower(qc, "line", 3)
    back = qasm3.loads(emit_qasm(low))
    back.metadata = dict(qc.metadata)
    assert back.count_ops() == low.count_ops()
    from mqt import qcec
    from qiskit import QuantumCircuit

    def plain(c):  # QASM3 import yields physical-qubit ($k) bits; re-home both on one plain register
        p = QuantumCircuit(c.num_qubits)
        return p.compose(c.remove_final_measurements(inplace=False), range(c.num_qubits))
    r = qcec.verify(plain(low), plain(back), run_zx_checker=False, parallel=False)
    assert "equivalent" in str(r.equivalence) and "not" not in str(r.equivalence)
