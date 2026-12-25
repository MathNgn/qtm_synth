"""Closed-loop tests for the physical-layer spike. Run: python -m pytest -q tests"""
import dataclasses, os
import pytest
from phys_spike import chain
from phys_spike.cpw_fem import cpw_fem

INTENT = {"device": "transmon_readout", "f01_GHz": 5.0, "anharmonicity_MHz": -250, "resonator_GHz": 7.0, "g_MHz": 80}


@pytest.fixture(scope="module")
def cpw():
    return chain.cpw_analytic()


@pytest.fixture(scope="module")
def tuned(cpw):
    return chain.design_for(INTENT, cpw)


@pytest.fixture(scope="module")
def nominal(cpw):
    return chain.design_for(INTENT, cpw, tune_coupler=False)


def test_scqubits_targets():
    t = chain.solve_targets(INTENT)
    f, a = chain.transmon_levels(t["EJ_GHz"], t["EC_GHz"])
    assert abs(f - 5.0) < 1e-6 and abs(a * 1e3 + 250) < 1e-3
    assert abs(t["err_f01_kHz"]) < 1 and abs(t["err_alpha_kHz"]) < 1
    assert abs(t["EJ_over_EC"] - 68.79) < 0.1


def test_tuned_passes_but_not_certified(tuned):
    r = chain.check(INTENT, tuned)
    assert r["pass"] is True
    assert r["certified"] is False and r["cap_provenance"] == "extrapolated"


def test_nominal_fails_on_g_only(nominal):
    r = chain.check(INTENT, nominal)
    assert r["pass"] is False
    assert not r["items"]["g_frac"]["pass"]
    assert r["items"]["f01_MHz"]["pass"] and r["items"]["resonator_MHz"]["pass"]


@pytest.mark.parametrize("mutate", [
    lambda d: dataclasses.replace(d, resonator_length_um=d.resonator_length_um * 0.9),  # wrong geometry
    lambda d: dataclasses.replace(d, LJ_nH=d.LJ_nH * 1.2),                              # wrong junction
])
def test_negative_control_must_fail(tuned, mutate):
    r = chain.check(INTENT, mutate(tuned))
    assert r["pass"] is False


def test_gds_written(tuned, tmp_path):
    gds = tmp_path / "t.gds"
    info = chain.layout(tuned, str(gds))
    assert gds.exists() and gds.stat().st_size > 1000
    assert info["w_um"] > 500 and info["h_um"] > 500


def test_local_fem_matches_zero_thickness_analytic(cpw):
    r = cpw_fem(w=cpw["w_um"], s=cpw["s_um"], h_sub=cpw["h_um"], eps_r=cpw["eps_r"])
    assert abs(r["eps_eff"] / 6.22456 - 1) < 1e-3
