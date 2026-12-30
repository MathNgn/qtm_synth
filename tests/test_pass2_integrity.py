"""Regression cases from the private circuit integrity review."""
import pytest

from qtm_synth import pipeline
from qtm_synth.intent import Intent
from qtm_synth.nl import explain, parse


@pytest.mark.parametrize("backend", ["rules", "recorded", "llm"])
@pytest.mark.parametrize(("text", "reason"), [
    ("Estimate the phase 0.25 radians to 4 bits", "turns"),
    ("Prepare a 4-qubit GHZ state with a minus sign on a line", "positive"),
    ("Prepare a 5-qubit GHZ state on a ring", "target"),
    ("Prepare a 3-qubit GHZ state with amplitude damping", "noiseless"),
    ("QPE phase 90° with four bits", "turns"),
    ("GHZ− on five qubits", "positive"),
])
def test_clarification_before_backend(text, reason, backend):
    result = parse(text, backend=backend, complete=lambda _: pytest.fail("unexpected model call"))
    assert result.intent is None and result.confidence == 0
    assert reason in result.questions[0]


def test_supported_requests():
    phase = parse("Estimate the phase 0.3125 to 5 bits on a heavy-hex device").intent
    assert phase.params["phase"] == 0.3125 and "turns" in explain(phase)
    assert parse("Prepare a 5-qubit GHZ state on a grid").intent.target == "grid"
    ring = parse("QAOA MaxCut on a 5-node cycle with 2 layers").intent
    assert (ring.params["graph"], ring.params["n"], ring.params["p"]) == ("ring", 5, 2)


@pytest.mark.parametrize("sample_ok", [True, False])
def test_quality_is_not_correctness(tmp_path, monkeypatch, sample_ok):
    # Make sample success deterministic, independent of the simulator's RNG.
    monkeypatch.setattr(pipeline, "simulate", lambda c, shots, seed: {"0101" if sample_ok else "0000": shots})
    intent = Intent("qaoa", dict(n=4, graph="ring", gammas=[0.0], betas=[0.0]))
    run = pipeline.run_intent(intent, tmp_path, diagrams=False)
    quality = run.summary["quality_check"]
    assert quality == run.certificate["quality_check"]
    assert quality["ok"] is False and quality["expected_cut"] == pytest.approx(2)
    assert run.summary["certified"] and run.summary["answer_ok"] is sample_ok
    assert run.ok is sample_ok
    replay = pipeline.recheck(tmp_path)
    assert replay["certified"] and replay["ok"] is sample_ok
    assert replay["recorded_quality_check"] == quality
    assert "Expected performance: **fail**" in (tmp_path / "report.md").read_text()


def test_skipped_is_not_a_passing_sample(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MAX_SIM_QUBITS", 1)
    result = pipeline.run_intent(Intent("ghz"), tmp_path, diagrams=False)
    assert result.summary["certified"] and result.summary["answer_ok"] is None
    assert not result.ok and result.summary["quality_check"]["ok"] is None
    replay = pipeline.recheck(tmp_path)
    assert replay["certified"] and not replay["ok"]
