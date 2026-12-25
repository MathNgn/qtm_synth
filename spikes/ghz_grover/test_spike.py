import pytest
from spike import (EXAMPLES, BASIS, SHOTS, build, lower, parse_intent, verify,
                   pipeline, topology, mapping)


@pytest.mark.parametrize("prompt", EXAMPLES+["Grover search for |001> on 3 qubits"])
def test_pipeline(prompt, tmp_path):
    for target in ("hex", "line"):
        for level in (0, 3):
            row = pipeline(prompt, target, level, tmp_path)
            c = lower(build(row["intent"]), target, level)
            assert set(c.count_ops()) <= set(BASIS)
            edges = set(topology(target).get_edges())
            for op in c.data:
                if len(op.qubits) == 2:
                    assert tuple(c.find_bit(q).index for q in op.qubits) in edges
            counts = row["counts"]
            assert sum(counts.values()) == SHOTS
            if row["intent"]["kind"] == "ghz":
                assert set(counts) == {"000", "111"}
                assert 0.45 < counts["111"]/SHOTS < 0.55
            else:
                assert counts[row["intent"]["marked"]]/SHOTS > 0.92
    assert len(list(tmp_path.glob("*.json"))) == 4
    assert all(f.read_text().startswith("OPENQASM 3") for f in tmp_path.glob("*.qasm"))


def test_bad_intent():
    with pytest.raises(ValueError):
        parse_intent("Do something else")
    with pytest.raises(ValueError):
        build({"width": 3, "kind": "grover", "marked": "12"})


def test_negative_control():
    a = build(parse_intent(EXAMPLES[0]))
    b = lower(a, "hex", 3)
    b.x(mapping(b)[0])
    assert verify(a, b) in {"not_equivalent", "probably_not_equivalent"}
