"""Test the public agent functions and the optional SDK transport."""
import asyncio
import sys
import tempfile
from pathlib import Path

import pytest

from qtm_synth import mcp_server as tools

H = 'OPENQASM 2.0; include "qelib1.inc"; qreg q[1]; h q[0];'


def test_front_end() -> None:
    assert "ghz" in tools.list_designs()["designs"]
    result = tools.parse_intent("a 4 qubit GHZ state")
    assert "n=4" in tools.explain_intent(result["intent"])
    assert not tools.synthesize(text="something ambiguous")["ok"]
    # Bad calls come back as structured errors, not exceptions.
    assert not tools.synthesize(text="cat", intent=result["intent"])["ok"]
    assert not tools.synthesize(intent={"design": "ghz", "python": "pass"})["ok"]
    with pytest.raises(ValueError):
        tools.draw_circuit(qasm='OPENQASM 2.0; include "custom.inc";')


def test_draw_and_verify() -> None:
    assert "H" in tools.draw_circuit(qasm=H)
    assert "H" in tools.draw_circuit(intent={"design": "ghz"})
    assert tools.verify_equivalence(H, H)["ok"]
    assert not tools.verify_equivalence(H, H.replace("h q", "x q"))["ok"]


def test_intent_roundtrip() -> None:
    parsed = tools.parse_intent("Grover for 001")
    assert "001" in tools.explain_intent(parsed["intent"])


def test_qasm3() -> None:
    pytest.importorskip("qiskit_qasm3_import")
    h3 = 'OPENQASM 3.0; include "stdgates.inc"; qubit q; h q;'
    assert tools.verify_equivalence(H, h3)["ok"]


def test_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    result = tools.synthesize("GHZ n=2", target="full", opt_level=0)
    assert result["ok"] and result["summary"]
    assert (Path(result["outdir"]) / "certificate.json").is_file()


def test_minimize() -> None:
    result = tools.minimize_oracle([0, 1], 2)
    if result["ok"]:
        assert result["cubes"]
    else:
        assert "not available" in result["error"]


def test_stdio() -> None:
    mcp = pytest.importorskip("mcp")
    if not hasattr(mcp, "Client"):
        pytest.skip("Round trip uses the high-level MCP SDK client")

    async def exchange() -> None:
        server = mcp.StdioServerParameters(command=sys.executable,
                                            args=["-m", "qtm_synth.mcp_server"])
        async with mcp.Client(server) as client:
            names = {item.name for item in (await client.list_tools()).tools}
            assert names == {"list_designs", "parse_intent", "explain_intent", "synthesize",
                             "verify_equivalence", "draw_circuit", "minimize_oracle"}
            result = await client.call_tool("parse_intent", {"text": "GHZ n=4"})
            assert result.structured_content["intent"]["params"]["n"] == 4

    asyncio.run(asyncio.wait_for(exchange(), timeout=15))
