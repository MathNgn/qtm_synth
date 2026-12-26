"""End-to-end pipeline certification tests for QPE and QAOA."""

from __future__ import annotations

import pytest

from qtm_synth.designs import qaoa
from qtm_synth.intent import Intent, TARGETS
from qtm_synth.pipeline import run_intent


@pytest.mark.parametrize("design", ("qpe", "qaoa"))
@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("opt_level", (0, 3))
def test_pipeline_all_targets_and_opt_levels(design: str, target: str, opt_level: int) -> None:
    res = run_intent(
        Intent(design, target=target, opt_level=opt_level, shots=1000, seed=7),
        diagrams=False,
    )
    assert res.ok, res.summary["failures"]
    assert res.summary["verdict"] == "CERTIFIED"
    assert res.summary["answer_ok"] is True


def test_qaoa_resolve_params_recorded_and_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    res = run_intent(Intent("qaoa", target="line", opt_level=1, shots=500, seed=7), diagrams=False)
    assert res.ok and res.summary["verdict"] == "CERTIFIED"

    resolved = res.summary["resolved_params"]
    assert len(resolved["gammas"]) == 1
    assert len(resolved["betas"]) == 1
    assert res.certificate["reference_check"]["resolved_params"] == resolved

    # Once resolved, build() must use the provided angles without re-searching.
    def fail_if_called(*args, **kwargs):
        raise AssertionError("build() re-ran classical optimisation on resolved params")

    monkeypatch.setattr(qaoa, "minimize", fail_if_called)
    qc = qaoa.build(resolved)
    assert qc.num_qubits == 4
    assert qaoa.reference_check(resolved, qc)["ok"] is True


@pytest.mark.parametrize(
    ("design", "params"),
    [
        ("qpe", {"precision": 6, "phase": 0.3125}),
        ("qpe", {"precision": 8, "phase": 0.3125}),
        ("qaoa", {"graph": "ring", "n": 6, "p": 2}),
        ("qaoa", {"graph": "complete", "n": 5, "p": 1}),
    ],
)
def test_pipeline_non_default_sizes(design: str, params: dict) -> None:
    res = run_intent(
        Intent(design, params=params, target="grid", opt_level=2, shots=1000, seed=7),
        diagrams=False,
    )
    assert res.ok, res.summary["failures"]
    assert res.summary["verdict"] == "CERTIFIED"
    assert res.summary["answer_ok"] is True


@pytest.mark.parametrize("design", ("qpe", "qaoa"))
def test_tampered_pipeline_run_is_rejected(design: str) -> None:
    def tamper(name: str, circ):
        if name == "mapping":
            circ = circ.copy()
            circ.x(0)
        return circ

    res = run_intent(
        Intent(design, target="line", opt_level=2, shots=500, seed=7),
        diagrams=False,
        _tamper=tamper,
    )
    assert not res.ok
    assert res.summary["verdict"] == "REJECTED"
    assert res.summary["failures"]
