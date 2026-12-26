"""Core pipeline: lowering, the checker gate, certificates, the command line."""

import json

import pytest
from qiskit import QuantumCircuit
from qiskit.circuit.random import random_circuit
from qiskit.quantum_info import Operator

from qtm_synth import certificate as cert_mod
from qtm_synth.cli import main
from qtm_synth.intent import Intent, IntentError
from qtm_synth.lower import BASIS, embed, lower_circuit, target_edges, undo_permutation
from qtm_synth.pipeline import recheck, run_intent
from qtm_synth.verify import check_by_matrix, check_equivalence

TARGETS = ("line", "grid", "heavy_hex", "full")


def _independent(c, r):
    """Matrix comparison that does not go through QCEC."""
    lay = r.layout
    return Operator(embed(c, lay["initial"], r.circuit.num_qubits)).equiv(
        Operator(undo_permutation(r.circuit, lay["initial"], lay["final"])))


@pytest.mark.parametrize("target", TARGETS)
def test_target_graph_is_connected_and_sized(target):
    import networkx as nx

    for n in (2, 5, 9, 13):
        g = nx.Graph(target_edges(target, n))
        assert g.number_of_nodes() == n and nx.is_connected(g)


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("level", (0, 1, 2, 3))
def test_lowering_random_circuits(target, level):
    for seed in (1, 2):
        c = random_circuit(4, 6, max_operands=3, seed=seed)
        c.swap(0, 3)
        r = lower_circuit(c, target=target, opt_level=level)
        assert r.ok, r.failures
        assert _independent(c, r)
        assert {i.operation.name for i in r.circuit.data} <= set(BASIS)
        allowed = {tuple(e) for e in r.target["edges"]} | {tuple(reversed(e)) for e in r.target["edges"]}
        for i in r.circuit.data:
            if len(i.qubits) == 2:
                assert tuple(r.circuit.find_bit(q).index for q in i.qubits) in allowed
        assert all(s["check"]["verdict"] in ("equivalent", "equivalent_up_to_global_phase") for s in r.stages)


@pytest.mark.parametrize("stage", ("synthesis", "mapping", "cleanup"))
def test_corrupted_stage_is_rejected(stage):
    c = random_circuit(4, 6, max_operands=2, seed=3)

    def tamper(name, circ):
        if name == stage:
            circ = circ.copy()
            circ.x(1)
        return circ

    r = lower_circuit(c, target="line", opt_level=2, _tamper=tamper)
    assert not r.ok
    assert any(stage in f for f in r.failures)
    assert r.stages[-1]["name"] == stage  # nothing runs after a failed check


def test_subtle_corruption_is_rejected():
    c = random_circuit(5, 8, max_operands=2, seed=5)

    def tamper(name, circ):
        if name == "mapping":
            circ = circ.copy()
            circ.rz(1e-3, 2)  # a one-milliradian error
        return circ

    assert not lower_circuit(c, target="grid", opt_level=1, _tamper=tamper).ok


def test_checker_rejects_bad_inputs():
    a = QuantumCircuit(2)
    a.h(0)
    b = QuantumCircuit(3)
    assert check_equivalence(a, b).verdict == "rejected_input"
    m = QuantumCircuit(2, 2)
    m.measure(0, 0)
    assert not check_equivalence(m, m).ok
    z = QuantumCircuit(2)
    z.h(0)
    z.z(1)
    assert check_equivalence(a, a).ok and not check_equivalence(a, z).ok
    assert check_by_matrix(a, z)["ok"] is False


def test_global_phase_is_reported_not_hidden():
    a = QuantumCircuit(1)
    a.z(0)
    b = QuantumCircuit(1)
    b.x(0)
    b.z(0)
    b.x(0)  # equals -Z
    assert check_equivalence(a, b).ok
    cc = check_by_matrix(a, b)
    assert cc["ok"] is True and cc["same_global_phase"] is False


def test_plugin_pass_is_checked_and_optional():
    c = random_circuit(4, 6, max_operands=2, seed=11)
    r = lower_circuit(c, target="line", opt_level=2, passes=("zx",))
    assert r.ok and [s["name"] for s in r.stages][1] == "zx"
    assert _independent(c, r)
    with pytest.raises(ValueError):
        lower_circuit(c, passes=("nope",))


def test_run_writes_certificate_and_recheck_passes(tmp_path):
    res = run_intent(Intent("ghz", {"n": 4}, target="heavy_hex"), tmp_path)
    assert res.ok and res.summary["verdict"] == "CERTIFIED"
    cert = json.loads((tmp_path / "certificate.json").read_text())
    assert cert_mod.self_consistent(cert)
    for f in ("intent.json", "logical.qasm", "lowered.qasm", "pipeline.mmd", "report.md", "logical.txt"):
        assert (tmp_path / f).exists()
    assert recheck(tmp_path)["ok"]
    # Edit a stage file on disk: the recheck must notice.
    p = tmp_path / "stages" / "02_mapping.qasm"
    text = p.read_text().splitlines()
    idx = max(i for i, line in enumerate(text) if line.startswith("cx"))
    del text[idx]
    p.write_text("\n".join(text) + "\n")
    bad = recheck(tmp_path)
    assert not bad["ok"] and bad["problems"]
    # Edit the certificate: its own hash must stop matching.
    cert["verdict"] = "CERTIFIED "
    assert not cert_mod.self_consistent(cert)


def test_tampered_run_is_rejected(tmp_path):
    def tamper(name, circ):
        if name == "mapping":
            circ = circ.copy()
            circ.x(0)
        return circ

    res = run_intent(Intent("ghz", {"n": 3}), tmp_path, diagrams=False, _tamper=tamper)
    assert not res.ok and res.summary["verdict"] == "REJECTED"
    assert not (tmp_path / "lowered.qasm").exists()


def test_intent_validation_messages():
    with pytest.raises(IntentError, match="unknown design"):
        Intent.from_dict({"design": "teleport_the_cat"})
    with pytest.raises(IntentError, match="above the maximum"):
        Intent.from_dict({"design": "ghz", "params": {"n": 999}})
    with pytest.raises(IntentError, match="no parameters"):
        Intent.from_dict({"design": "ghz", "params": {"qubits": 3}})
    with pytest.raises(IntentError, match="unknown intent fields"):
        Intent.from_dict({"design": "ghz", "code": "import os"})
    with pytest.raises(IntentError, match="unknown target"):
        Intent.from_dict({"design": "ghz", "target": "moon"})


def test_cli_run_and_selftest(tmp_path, capsys):
    f = tmp_path / "i.json"
    f.write_text(json.dumps({"design": "ghz", "params": {"n": 3}, "target": "grid"}))
    assert main(["run", str(f), "-o", str(tmp_path / "out"), "--no-diagrams"]) == 0
    assert "CERTIFIED" in capsys.readouterr().out
    assert main(["check", str(tmp_path / "out")]) == 0
    assert main(["verify", str(tmp_path / "out" / "stages" / "00_logical.qasm"),
                 str(tmp_path / "out" / "stages" / "01_synthesis.qasm")]) == 0
    assert main(["list"]) == 0


def test_idle_wire_is_not_borrowed_as_clean_ancilla():
    # A three-control Toffoli next to an idle wire: Qiskit's default assumption that
    # qubits start in |0> lets it borrow the idle wire, which is not a unitary identity.
    c = QuantumCircuit(5)
    c.h(4)
    c.mcx([0, 2, 3], 4)
    c.h(4)
    for level in (0, 2, 3):
        r = lower_circuit(c, target="full", opt_level=level)
        assert r.ok, r.failures
        assert _independent(c, r)


# ---- block-by-block lowering -------------------------------------------------

def _random_blocks(n, count, seed):
    from qiskit.circuit.random import random_circuit
    return [(f"b{k}", random_circuit(n, 4, max_operands=3, seed=seed + k)) for k in range(count)]


@pytest.mark.parametrize("target", ["line", "heavy_hex"])
def test_lower_blocks_matches_whole_circuit(target):
    from qiskit import QuantumCircuit
    from qtm_synth.lower import embed, lower_blocks, undo_permutation
    from qtm_synth.verify import check_by_matrix

    blocks = _random_blocks(5, 4, 100)
    res = lower_blocks(blocks, target=target, opt_level=2)
    assert res.ok, res.failures
    assert len([s for s in res.stages if s["name"].startswith("block")]) == 4
    assert all(s["check"]["ok"] for s in res.stages)
    whole = QuantumCircuit(5)
    for _, b in blocks:
        whole.compose(b, range(5), inplace=True)
    # Independent of the checker and of the composition argument: full matrices.
    ref = embed(whole, res.layout["initial"], 5)
    cand = undo_permutation(res.circuit, res.layout["initial"], res.layout["final"])
    assert check_by_matrix(ref, cand)["ok"]


def test_lower_blocks_rejects_a_corrupted_block():
    from qtm_synth.lower import lower_blocks

    def tamper(stage, c):
        if stage.startswith("b2/") and stage.endswith("mapping"):
            c = c.copy()
            c.rz(1e-3, 0)
        return c

    res = lower_blocks(_random_blocks(4, 4, 200), target="line", _tamper=tamper)
    assert not res.ok
    assert any("block 2" in f for f in res.failures)


def test_stimuli_check_sees_a_difference_and_an_identity():
    from qiskit.circuit.random import random_circuit
    from qtm_synth.verify import check_by_stimuli

    a = random_circuit(6, 5, max_operands=2, seed=5)
    assert check_by_stimuli(a, a.copy())["ok"] is True
    b = a.copy()
    b.rz(1e-2, 3)
    assert check_by_stimuli(a, b)["ok"] is False
    assert check_by_stimuli(a, a, count=0)["ran"] is False


def test_cli_oracle(capsys):
    from qtm_synth.cli import main

    assert main(["oracle", "0,3,5,7", "-n", "3"]) == 0
    out = capsys.readouterr().out
    assert "all checks pass" in out and "<- chosen" in out
    assert main(["oracle", "x0 & x1 | x2"]) == 0
    assert main(["oracle", "5,9"]) == 2          # no -n given


def test_auto_mode_switches_to_blocks_for_long_circuits():
    from qtm_synth.designs import get_design
    from qtm_synth.pipeline import BLOCK_THRESHOLD_GATES

    shor = get_design("shor")
    small = shor.build(shor.resolve_params({"N": 15}))
    big = shor.build(shor.resolve_params({"N": 21}))
    assert small.size() <= BLOCK_THRESHOLD_GATES < big.size()


def test_certificate_wording_matches_the_mode(tmp_path):
    from qtm_synth.intent import Intent
    from qtm_synth.pipeline import run_intent

    whole = run_intent(Intent("ghz", {"n": 3}, "line"), None, diagrams=False).certificate
    assert any("final circuit was reported equivalent" in s for s in whole["what_this_establishes"])
    blocks = run_intent(Intent("shor", {"N": 15}, "line"), None, diagrams=False, mode="blocks").certificate
    assert blocks["verdict"] == "CERTIFIED"
    assert any("composition" in s for s in blocks["what_this_establishes"])
    assert not any("final circuit was reported equivalent" in s for s in blocks["what_this_establishes"])
    assert any("never saw the whole circuit" in s for s in blocks["what_this_does_not_establish"])


# --- recheck must start from the intent and cover every file (adversarial review F1, F2, F14, F15) ---

def _forge(folder, edit):
    """Apply `edit(folder, cert)`, then redo every file hash and the certificate's own hash."""
    from qtm_synth.pipeline import _sha256_text

    cert = json.loads((folder / "certificate.json").read_text())
    edit(folder, cert)
    for rel in cert["files"]:
        if (folder / rel).exists():
            cert["files"][rel] = _sha256_text((folder / rel).read_text())
    cert["certificate_sha256"] = cert_mod.digest({k: v for k, v in cert.items() if k != "certificate_sha256"})
    cert_mod.write(cert, folder / "certificate.json")
    return recheck(folder)


def _x_before_measure(folder, cert):
    p = folder / "lowered.qasm"
    p.write_text(p.read_text().replace("c[0] = measure", "x q[0];\nc[0] = measure", 1))


def _swap_readout(folder, cert):
    import re

    p = folder / "lowered.qasm"
    text = p.read_text()
    (c0, q0), (c1, q1) = re.findall(r"c\[(\d+)\] = measure q\[(\d+)\];", text)[:2]
    text = text.replace(f"c[{c0}] = measure q[{q0}];", "@")
    text = text.replace(f"c[{c1}] = measure q[{q1}];", f"c[{c1}] = measure q[{q0}];")
    p.write_text(text.replace("@", f"c[{c0}] = measure q[{q1}];"))


def _same_wrong_gate_everywhere(folder, cert):
    from qiskit import qasm3

    for rel in cert["files"]:
        if rel.endswith(".qasm") and rel != "lowered.qasm":
            c = qasm3.loads((folder / rel).read_text())
            c.x(0)
            (folder / rel).write_text(qasm3.dumps(c))


def _drop_stages(folder, cert):
    cert["lowering"]["stages"] = []
    n = len(cert["lowering"]["layout"]["initial"])
    cert["lowering"]["layout"] = {"initial": list(range(n)), "final": list(range(n))}
    p = folder / "lowered.qasm"
    text = p.read_text()
    i = text.index("cx ")
    p.write_text(text[:i] + text[text.index("\n", i) + 1:])


def _change_intent(folder, cert):
    cert["intent"]["params"]["n"] = 5
    cert["intent_sha256"] = cert_mod.digest(cert["intent"])
    (folder / "intent.json").write_text(json.dumps(cert["intent"]) + "\n")


def _flip_verdict(folder, cert):
    cert["verdict"], cert["failures"] = "CERTIFIED", []


@pytest.mark.parametrize("edit", [_x_before_measure, _swap_readout, _same_wrong_gate_everywhere,
                                  _drop_stages, _change_intent])
def test_recheck_rejects_consistent_forgeries(tmp_path, edit):
    assert run_intent(Intent("ghz", {"n": 4}, target="line"), tmp_path, diagrams=False).ok
    assert recheck(tmp_path)["ok"]
    r = _forge(tmp_path, edit)
    assert not r["ok"] and r["problems"]


def test_recheck_rejects_a_missing_stage_file_and_a_flipped_verdict(tmp_path):
    def tamper(name, circ):
        if name == "mapping":
            circ = circ.copy()
            circ.x(0)
        return circ

    bad = tmp_path / "bad"
    assert not run_intent(Intent("ghz", {"n": 4}), bad, diagrams=False, _tamper=tamper).ok
    assert not _forge(bad, _flip_verdict)["ok"]          # REJECTED relabelled CERTIFIED
    good = tmp_path / "good"
    assert run_intent(Intent("ghz", {"n": 4}), good, diagrams=False).ok
    (good / "stages" / "02_mapping.qasm").unlink()
    r = recheck(good)
    assert not r["ok"] and any("missing" in p for p in r["problems"])


@pytest.mark.parametrize("intent", [Intent("qaoa", {"n": 4}, target="grid"),
                                    Intent("qpe", {"precision": 4}, target="heavy_hex"),
                                    Intent("grover", {"n": 3, "marked": ["101"]})])
def test_recheck_has_no_false_alarm(tmp_path, intent):
    assert run_intent(intent, tmp_path, diagrams=False).ok
    r = recheck(tmp_path)
    assert r["ok"], r["problems"]


def test_recheck_blocks_mode(tmp_path):
    assert run_intent(Intent("shor", {"N": 15}), tmp_path, diagrams=False, mode="blocks").ok
    assert recheck(tmp_path)["ok"]
    assert not _forge(tmp_path, _x_before_measure)["ok"]


def test_answer_check_is_part_of_ok(tmp_path):
    """Shor with base 14 for N=15 lowers correctly and yields no factors: certified, but not ok."""
    res = run_intent(Intent("shor", {"N": 15, "a": 14}), tmp_path, diagrams=False)
    assert res.summary["certified"] and not res.summary["answer_ok"] and not res.ok
    assert res.certificate["answer_check"] == {**res.certificate["answer_check"], "ran": True, "ok": False}
    assert not recheck(tmp_path)["ok"]


def test_certificate_states_tolerance_and_scope():
    res = run_intent(Intent("ghz", {"n": 3}), diagrams=False)
    text = " ".join(res.certificate["what_this_does_not_establish"])
    for phrase in ("1e-8", "not signed", "specified input", "answer"):
        assert phrase in text
