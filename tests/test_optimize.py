"""Tests for qtm_synth.optimize: cube covers, ESOP forms, phase oracles and their checks."""

from __future__ import annotations

import itertools
import random

import pytest

from qtm_synth.optimize import cubecover as cc
from qtm_synth.optimize import oracle as orc


def _rand_fn(rng: random.Random, n: int, p: float) -> list[int]:
    return [m for m in range(1 << n) if rng.random() < p]


# ----------------------------------------------------------------- cube algebra


def test_bit_order_convention():
    assert cc.minterm_cube(6, 3) == "011"  # Qiskit "110" reversed
    assert sorted(cc.cube_minterms("1-0")) == [1, 3]


def test_disjoint_sharp_is_exact_and_disjoint():
    rng = random.Random(3)
    for _ in range(200):
        a = "".join(rng.choice("01-") for _ in range(5))
        b = "".join(rng.choice("01-") for _ in range(5))
        pieces = cc.disjoint_sharp(a, b)
        want = set(cc.cube_minterms(a)) - set(cc.cube_minterms(b))
        got = [m for p in pieces for m in cc.cube_minterms(p)]
        assert sorted(got) == sorted(want)  # exact and no overlap (no duplicates)


def test_exorlink_and_merge_preserve_xor():
    rng = random.Random(4)
    for _ in range(300):
        a = "".join(rng.choice("01-") for _ in range(4))
        b = "".join(rng.choice("01-") for _ in range(4))
        want = cc.truth_table_xor([a, b], 4)
        for c1, c2 in orc._exorlinks(a, b):
            assert cc.truth_table_xor([c1, c2], 4) == want
        assert cc.truth_table_xor(orc.esop_merge([a, b]), 4) == want


@pytest.mark.parametrize("n", [3, 4, 5])
def test_esop_forms_compute_f(n):
    rng = random.Random(10 + n)
    for _ in range(6):
        on = _rand_fn(rng, n, 0.45)
        tt = [int(m in set(on)) for m in range(1 << n)]
        cover = cc.minimize(on, n).cubes
        assert cc.truth_table_xor(orc.dsop_from_cover(cover), n) == tt
        assert cc.truth_table_xor(orc.sop_inclusion_exclusion(cover), n) == tt
        for p in (0, 1, (1 << n) - 1):
            assert cc.truth_table_xor(orc.reed_muller(on, n, p), n) == tt
        # exorcism preserves the XOR of its seed, so the seed must already be an ESOP of f
        seed = orc.dsop_from_cover(cover)
        assert cc.truth_table_xor(orc.exorcism(seed, time_budget_s=0.5), n) == tt
        assert cc.truth_table_xor(orc.exorcism(cover, time_budget_s=0.5), n) == \
            cc.truth_table_xor(cover, n)


# ----------------------------------------------------------------- minimization


def test_qm_exact_matches_brute_force():
    rng = random.Random(2)
    for n in (3, 4):
        for _ in range(25):
            on = _rand_fn(rng, n, 0.5)
            if not on:
                continue
            dc = [m for m in range(1 << n) if m not in on and rng.random() < 0.2]
            cover, proven, _ = cc.qm_minimize(on, n, dc)
            assert proven and cc.verify_sop(cover, on, n, dc)["ok"]
            primes = cc.prime_implicants(on, n, dc)
            best = next(k for k in range(1, len(primes) + 1)
                        if any(cc.verify_sop(s, on, n, dc)["ok"]
                               for s in itertools.combinations(primes, k)))
            assert len(cover) == best


def test_minimize_fallback_is_labelled_qm():
    r = cc.minimize([0, 1, 3, 7], 3, use_topospine=False)
    assert r.method == "qm" and r.certified_optimal is True and r.cost == 2
    assert r.meta["verified"]["ok"]


@pytest.mark.skipif(cc.topospine_info() is None, reason="topospine not installed")
def test_minimize_uses_topospine_and_records_version():
    r = cc.minimize([0, 1, 3, 7], 3)
    assert r.method == "topospine" and r.meta["topospine"]["version"]
    assert r.cost == 2 and r.certified_optimal is True


def test_minimize_with_dont_cares_is_always_verified():
    # ON {000,001,011,111} in cube notation with DC 110 / 100: TopoSpine 0.2.0
    # (commit b4776634) espresso_horn_minimize returned a wrong or non-minimal cover here.
    on = [0, 4, 6, 7]
    for dc in ([3], [1]):
        r = cc.minimize(on, 3, dc)
        assert cc.verify_sop(r.cubes, on, 3, dc)["ok"]
        assert r.cost == 2 and r.certified_optimal is True


def test_random_covers_verified_and_certificates_honest():
    rng = random.Random(1)
    for n in (4, 5):
        for t in range(8):
            on = _rand_fn(rng, n, 0.4)
            dc = [m for m in range(1 << n) if m not in on and rng.random() < 0.15] if t % 2 else []
            r = cc.minimize(on, n, dc)
            assert cc.verify_sop(r.cubes, on, n, dc)["ok"]
            if r.certified_optimal:
                assert r.cost == r.meta["independent_exact"]["cost"]


def test_mutant_cover_rejected_by_sop_check():
    on = [0, 4, 6, 7]
    good = cc.minimize(on, 3).cubes
    assert not cc.verify_sop(good[:-1], on, 3)["ok"]  # drops ON minterms
    assert not cc.verify_sop(good + ["1--"], on, 3)["ok"]  # touches OFF minterms


# ----------------------------------------------------------------- oracles


def test_parse_function_forms():
    assert orc.parse_function("x0 & x1 | x2", 3) == [3, 4, 5, 6, 7]
    assert orc.parse_function("01101001", 3) == [1, 2, 4, 7]
    assert orc.parse_function("101", 3) == [5]
    assert orc.parse_function(["101", 0], 3) == [0, 5]
    assert orc.parse_function("not (x0 ^ x1)", 2) == [0, 3]
    with pytest.raises(ValueError):
        orc.parse_function("x5", 3)


@pytest.mark.parametrize("spec,n", [("x0 & x1 | x2", 3), ([1, 2, 3, 5, 7, 11, 13], 4),
                                    ("x0 ^ x1 ^ x2 ^ x3", 4), ([0, 1, 2, 3, 4, 5, 6], 3)])
def test_phase_oracle_all_variants_pass_all_checks(spec, n):
    qc, rep = orc.phase_oracle(spec, n)
    assert rep["ok"] is True
    for name, row in rep["variants"].items():
        assert row["ok"] is True, (name, row.get("checks"))
        for key, chk in row["checks"].items():
            if isinstance(chk, dict):
                assert chk["ok"], (name, key, chk)
    assert rep["two_qubit"] <= rep["baseline_two_qubit"]
    assert orc.diag_check(qc, orc.parse_function(spec, n), n)["ok"]


def test_overlapping_sop_cover_is_not_a_phase_oracle():
    """The Sherlock point: a non-disjoint SOP cover used as MCZ gates computes XOR."""
    # f = x0 OR x1: minimum cover {1--, -1-} overlaps on x0 x1.  (Majority is a trap:
    # its three cubes overlap only on 111 with odd multiplicity, so XOR = OR there.)
    on, n = [1, 2, 3, 5, 6, 7], 3
    cover = cc.minimize(on, n).cubes
    assert cc.truth_table_or(cover, n) == [int(m in on) for m in range(8)]
    assert cc.truth_table_xor(cover, n) != [int(m in on) for m in range(8)]
    base = orc.phase_circuit([cc.minterm_cube(m, n) for m in on], n)
    low = orc.lower_basis(orc.phase_circuit(cover, n))
    chk = orc.check_variant(cover, None, low, on, n, base, orc.bitflip_circuit(
        [cc.minterm_cube(m, n) for m in on], n))
    assert not chk["ok"]


def test_mutation_wrong_cover_rejected_by_both_checks():
    on, n = [1, 2, 3, 5, 7, 11, 13], 4
    _, rep = orc.phase_oracle(on, n, method="dsop")
    good = rep["variants"]["dsop"]["cubes"]
    bad = good[:-1]  # drop one cube
    base = orc.phase_circuit([cc.minterm_cube(m, n) for m in on], n)
    base_bf = orc.bitflip_circuit([cc.minterm_cube(m, n) for m in on], n)
    chk = orc.check_variant(bad, None, orc.lower_basis(orc.phase_circuit(bad, n)), on, n,
                            base, base_bf)
    assert not chk["truth_table_xor"]["ok"]  # classical check
    assert not chk["qcec_vs_baseline"]["ok"]  # equivalence checker
    assert not chk["qcec_bitflip_vs_baseline"]["ok"]
    assert not chk["exact_unitary"]["ok"]
    assert not chk["ok"]


def test_complement_mutant_is_caught_although_phase_qcec_cannot_see_it():
    """U_{not f} = -U_f: equal up to global phase, so the phase-oracle QCEC check passes.
    The bit-flip QCEC check and the exact unitary check must reject it."""
    on, n = [5], 3
    off = [m for m in range(8) if m not in on]
    comp = [cc.minterm_cube(m, n) for m in off]
    base = orc.phase_circuit([cc.minterm_cube(m, n) for m in on], n)
    base_bf = orc.bitflip_circuit([cc.minterm_cube(m, n) for m in on], n)
    chk = orc.check_variant(comp, None, orc.lower_basis(orc.phase_circuit(comp, n)), on, n,
                            base, base_bf)
    assert chk["qcec_vs_baseline"]["ok"]  # documents the blind spot
    assert not chk["truth_table_xor"]["ok"]
    assert not chk["qcec_bitflip_vs_baseline"]["ok"]
    assert not chk["exact_unitary"]["ok"]
    assert not chk["ok"]


def test_fixed_method_and_bad_method():
    qc, rep = orc.phase_oracle([3], 2, method="minterm")
    assert rep["method"] == "minterm" and rep["ok"]
    with pytest.raises(ValueError):
        orc.phase_oracle([3], 2, method="nope")


def test_lowering_does_not_borrow_idle_wires_as_clean_ancillas():
    """Regression: with Qiskit's default qubits_initially_zero=True the cube 0-011 on five
    qubits (qubit 1 idle) lowered to a circuit that is wrong as a unitary."""
    c = "0-011"
    low = orc.lower_basis(orc.phase_circuit([c], 5))
    assert orc.diag_check(low, cc.cube_minterms(c), 5)["ok"]
