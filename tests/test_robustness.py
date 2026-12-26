# Copyright 2026 Alan J. Coppola
# SPDX-License-Identifier: Apache-2.0
"""Regression tests for adversarial review findings F16-F20, F24, and MCP F3."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from qtm_synth import cli, mcp_server
from qtm_synth.designs import get_design
from qtm_synth.intent import Intent, IntentError


def _gate_bomb_qasm(levels: int = 25) -> str:
    lines = [
        "OPENQASM 2.0;",
        'include "qelib1.inc";',
        "gate g0 a { x a; }",
    ]
    for i in range(1, levels):
        lines.append(f"gate g{i} a {{ g{i - 1} a; g{i - 1} a; }}")
    lines.extend(["qreg q[1];", f"g{levels - 1} q[0];"])
    return "\n".join(lines)


# ------------------------------------------------------------------ F16
@pytest.mark.parametrize("raw", ['{"design": 5}', '{"design": null}', '{"design": ""}', '{"design": ["ghz"]}'])
def test_f16_non_string_design_raises_intent_error(raw: str) -> None:
    with pytest.raises(IntentError):
        Intent.from_json(raw)


def test_f16_get_design_non_string_raises_key_error() -> None:
    with pytest.raises(KeyError):
        get_design(5)  # type: ignore[arg-type]


# ------------------------------------------------------------------ F17
@pytest.mark.parametrize(
    "payload",
    [
        {"design": "ghz", "seed": "x"},
        {"design": "ghz", "seed": -1},
        {"design": "ghz", "seed": True},
        {"design": "ghz", "seed": 1.5},
        {"design": "ghz", "opt_level": 2.0},
        {"design": "ghz", "opt_level": True},
        {"design": "ghz", "opt_level": False},
        {"design": "ghz", "opt_level": -1},
        {"design": "ghz", "opt_level": 4},
        {"design": "ghz", "shots": True},
        {"design": "ghz", "shots": False},
        {"design": "ghz", "shots": 100.0},
        {"design": "ghz", "shots": 0},
        {"design": "ghz", "target": ["line"]},
    ],
)
def test_f17_strict_scalar_validation(payload: dict) -> None:
    with pytest.raises(IntentError):
        Intent.from_json(json.dumps(payload))


def test_f17_valid_zero_seed_and_ints_accepted() -> None:
    it = Intent.from_json('{"design": "ghz", "seed": 0, "opt_level": 0, "shots": 1}')
    assert it.seed == 0
    assert it.opt_level == 0
    assert it.shots == 1


# ------------------------------------------------------------------ F18
@pytest.mark.parametrize(
    "argv",
    [
        ["design", "GHZ on 3 qubits", "--timeout", "0"],
        ["design", "GHZ on 3 qubits", "--timeout", "-5"],
        ["design", "GHZ on 3 qubits", "--timeout", "nan"],
        ["verify", "a.qasm", "b.qasm", "--timeout", "0"],
        ["check", "runs/x", "--timeout", "-1"],
    ],
)
def test_f18_cli_timeout_must_be_positive(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2
    assert "timeout must be > 0" in capsys.readouterr().err


# ------------------------------------------------------------------ F19
def test_f19_mcp_gate_bomb_refused_quickly() -> None:
    bomb = _gate_bomb_qasm(25)
    small = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\nx q[0];\n'

    t0 = time.perf_counter()
    res_draw = mcp_server.draw_circuit(qasm=bomb)
    dt_draw = time.perf_counter() - t0
    assert isinstance(res_draw, dict) and res_draw["ok"] is False
    assert "Expanded gate count" in res_draw["error"]
    assert dt_draw < 1.0

    t1 = time.perf_counter()
    res_ver = mcp_server.verify_equivalence(bomb, small)
    dt_ver = time.perf_counter() - t1
    assert isinstance(res_ver, dict) and res_ver["ok"] is False
    assert "Expanded gate count" in res_ver["error"]
    assert dt_ver < 1.0


def test_f19_mcp_qasm_length_and_width_caps() -> None:
    huge = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\n' + ("x q[0];\n" * 30_000)
    assert len(huge) > mcp_server.MAX_QASM_CHARS
    res_len = mcp_server.draw_circuit(qasm=huge)
    assert isinstance(res_len, dict) and res_len["ok"] is False
    assert "exceeds limit" in res_len["error"]

    wide = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[25];\nh q[0];\n'
    res_wide = mcp_server.draw_circuit(qasm=wide)
    assert isinstance(res_wide, dict) and res_wide["ok"] is False
    assert "24" in res_wide["error"]

    res_wide_ver = mcp_server.verify_equivalence(wide, wide)
    assert res_wide_ver["ok"] is False
    assert "24" in res_wide_ver["error"]


def test_f19_mcp_minimize_oracle_var_cap() -> None:
    for bad_n in (0, -1, 13, 16, True):
        res = mcp_server.minimize_oracle([0, 1], bad_n)  # type: ignore[arg-type]
        assert res["ok"] is False
        assert str(mcp_server.MAX_ORACLE_VARS) in res["error"]


# ------------------------------------------------------------------ F20
def test_f20_cli_missing_and_bad_files_clean_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Missing intent file
    rc = cli.main(["run", str(tmp_path / "no_such_intent.json")])
    err = capsys.readouterr().err
    assert rc == 2
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1

    # Missing run folder
    rc = cli.main(["check", str(tmp_path / "no_such_run")])
    err = capsys.readouterr().err
    assert rc == 2
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1

    # Bad QASM in verify
    bad_qasm = tmp_path / "bad.qasm"
    bad_qasm.write_text("OPENQASM 2.0;\nqreg q[2];\nfoo q[0];\n", encoding="utf-8")
    rc = cli.main(["verify", str(bad_qasm), str(bad_qasm)])
    err = capsys.readouterr().err
    assert rc == 2
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1

    # Missing QASM in draw
    rc = cli.main(["draw", str(tmp_path / "missing.qasm")])
    err = capsys.readouterr().err
    assert rc == 2
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1


# ------------------------------------------------------------------ F24
def test_f24_mcp_explain_and_synthesize_return_structured_errors() -> None:
    r_exp = mcp_server.explain_intent({"design": "ghz", "params": {"n": "x"}})
    assert isinstance(r_exp, dict) and r_exp["ok"] is False and r_exp["error"]

    r_both = mcp_server.synthesize(text="ghz", intent={"design": "ghz"})
    assert r_both["ok"] is False and "error" in r_both

    r_extra = mcp_server.synthesize(intent={"design": "ghz", "python": "pass"})
    assert r_extra["ok"] is False and "error" in r_extra


# ------------------------------------------------------------------ F3 (MCP)
def test_f3_mcp_synthesize_reports_certified_and_answer_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    # 1. Real passing run
    ok_res = mcp_server.synthesize(intent={"design": "ghz", "params": {"n": 2}}, target="full", opt_level=0)
    assert ok_res["ok"] is True
    assert ok_res["certified"] is True
    assert ok_res["answer_ok"] is True

    # 2. Certified lowering but failed answer check (e.g. Shor N=15, a=14)
    from qtm_synth import pipeline

    fake = SimpleNamespace(
        ok=True,  # simulates pre-lead-change pipeline where result.ok only checked CERTIFIED
        summary={"verdict": "CERTIFIED", "answer_ok": False},
        outdir=tmp_path,
    )
    monkeypatch.setattr(pipeline, "run_intent", lambda *a, **kw: fake)
    bad_ans = mcp_server.synthesize(intent={"design": "shor", "params": {"N": 15, "a": 14}})
    assert bad_ans["certified"] is True
    assert bad_ans["answer_ok"] is False
    assert bad_ans["ok"] is False
