"""End-to-end pipeline runs for the Shor design: certificates, answers, and a tampered run."""

from __future__ import annotations

import pytest

from qtm_synth.intent import Intent
from qtm_synth.pipeline import run_intent


def _factors(res) -> list[int] | None:
    return res.summary["simulation"]["interpretation"]["answer"]["factors"]


@pytest.mark.parametrize("target", ["line", "heavy_hex"])
def test_n15_certified_and_factored(target, tmp_path):
    res = run_intent(Intent("shor", {"N": 15}, target=target), tmp_path, diagrams=False)
    assert res.summary["verdict"] == "CERTIFIED", res.summary["failures"]
    assert res.ok and res.summary["answer_ok"] and _factors(res) == [3, 5]
    assert res.summary["resolved_params"]["a"] == 7


def test_n15_tampered_run_is_rejected(tmp_path):
    def tamper(name, circ):
        if name.endswith("mapping"):
            circ = circ.copy()
            circ.x(0)
        return circ

    res = run_intent(Intent("shor", {"N": 15}), tmp_path, diagrams=False, _tamper=tamper)
    assert not res.ok and res.summary["verdict"] == "REJECTED"


@pytest.mark.parametrize("k", [0, 1, 2])
def test_n21_modmul_blocks_certified(k, tmp_path):
    res = run_intent(Intent("shor", {"N": 21, "component": "modmul", "k": k}, target="line"),
                     tmp_path, diagrams=False)
    assert res.summary["verdict"] == "CERTIFIED", res.summary["failures"]
    assert res.summary["reference_check"]["ok"]


@pytest.mark.slow
@pytest.mark.parametrize("k", [0, 1, 2])
def test_n21_qft_adder_modmul_blocks_certified(k, tmp_path):
    res = run_intent(Intent("shor", {"N": 21, "component": "modmul", "k": k, "arith": "qft_adder"},
                            target="line"), tmp_path, diagrams=False)
    assert res.summary["verdict"] == "CERTIFIED", res.summary["failures"]


@pytest.mark.slow
def test_n21_order_finding_certified_block_by_block(tmp_path):
    res = run_intent(Intent("shor", {"N": 21}, target="line"), tmp_path, diagrams=False, mode="blocks")
    assert res.summary["verdict"] == "CERTIFIED", res.summary["failures"]
    assert res.summary["answer_ok"] and _factors(res) == [3, 7]
