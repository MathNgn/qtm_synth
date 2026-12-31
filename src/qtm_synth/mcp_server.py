"""Local stdio tools. The optional SDK is imported only by main()."""
from __future__ import annotations

import re
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .intent import IntentError
from .nl import checked_intent, explain, intent_schema, parse, supported_designs

MAX_QASM_CHARS = 200_000
MAX_QUBITS = 24
MAX_EXPANDED_GATES = 200_000
MAX_ORACLE_VARS = 12

_ATOMIC_GATES = frozenset({
    "id", "x", "y", "z", "h", "s", "sdg", "t", "tdg", "sx", "sxdg",
    "rx", "ry", "rz", "p", "u", "u1", "u2", "u3",
    "cx", "cy", "cz", "ch", "cp", "crx", "cry", "crz", "cu", "cu1", "cu3",
    "swap", "iswap", "ecr", "rxx", "ryy", "rzz", "rzx",
    "ccx", "cswap", "mcx", "measure", "reset",
})


class _LimitError(ValueError):
    """Input exceeded an MCP resource cap."""


def _expanded_gate_count(circuit: Any, cap: int = MAX_EXPANDED_GATES) -> int:
    """Count fully expanded gates without expanding the circuit, stopping early past ``cap``."""
    memo: dict[tuple[Any, ...], int] = {}
    visiting: set[tuple[Any, ...]] = set()

    def count_circ(circ: Any) -> int:
        total = 0
        for inst in circ.data:
            op = inst.operation
            name = op.name
            if name in ("barrier", "delay"):
                continue
            params_key = tuple(str(p) for p in getattr(op, "params", ()))
            key = (name, op.num_qubits, params_key)
            if key in memo:
                c_op = memo[key]
            elif key in visiting:
                return cap + 1
            else:
                defn = getattr(op, "_definition", None)
                if defn is None and name not in _ATOMIC_GATES:
                    try:
                        defn = op.definition
                    except Exception:  # noqa: BLE001
                        defn = None
                if defn is not None and len(defn.data) > 0:
                    visiting.add(key)
                    c_op = count_circ(defn)
                    visiting.discard(key)
                else:
                    c_op = 1
                memo[key] = c_op
            total += c_op
            if total > cap:
                return total
        return total

    return count_circ(circuit)


def list_designs() -> dict[str, Any]:
    """Show supported names, aliases, parameters and the intent JSON schema."""
    return {"designs": {k: {"summary": mod.SUMMARY, "params": mod.PARAMS,
                             "aliases": list(getattr(mod, "ALIASES", ()))}
                        for k, mod in supported_designs().items()},
            "schema": intent_schema()}


def parse_intent(text: str) -> dict[str, Any]:
    """Parse offline. Ask the returned questions before attempting synthesis."""
    return parse(text).to_dict()


def explain_intent(intent: dict) -> str | dict[str, Any]:
    """Restate a validated intent, including effective defaults.

    Returns ``{"ok": false, "error": "..."}`` if the intent is invalid.
    """
    try:
        return explain(checked_intent(intent))
    except (IntentError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def synthesize(text: str | None = None, intent: dict | None = None,
               target: str | None = None, opt_level: int | None = None) -> dict[str, Any]:
    """Synthesize exactly one text or intent input in a new local output folder.

    Returns ``ok`` (true only when both ``certified`` and ``answer_ok`` are true),
    along with explicit ``certified`` and ``answer_ok`` flags. Invalid inputs return
    ``{"ok": false, "error": "..."}``.
    """
    try:
        if (text is None) == (intent is None):
            raise ValueError("Supply either text or intent")
        if text is not None:
            parsed = parse(text)
            if parsed.intent is None:
                return {"ok": False, **parsed.to_dict()}
            intent = parsed.intent.to_dict()
        if not isinstance(intent, dict):
            raise IntentError("intent must be an object")
        options = dict(intent)
        if target is not None:
            options["target"] = target
        if opt_level is not None:
            options["opt_level"] = opt_level
        validated = checked_intent(options)
    except (IntentError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}

    from .pipeline import run_intent

    folder = Path(tempfile.mkdtemp(prefix="qtm-synth-"))
    result = run_intent(validated, outdir=folder)
    summary = result.summary
    certified = bool(summary.get("certified", summary.get("verdict") == "CERTIFIED"))
    answer_ok = summary.get("answer_ok")
    ok = bool(result.ok and certified and answer_ok)
    return {
        "ok": ok,
        "certified": certified,
        "answer_ok": answer_ok,
        "quality_check": summary.get("quality_check"),
        "summary": summary,
        "outdir": str(result.outdir or folder),
    }


def _read_qasm(qasm: str) -> Any:
    from qiskit import qasm2, qasm3

    if not isinstance(qasm, str):
        raise ValueError("qasm must be a string")
    if len(qasm) > MAX_QASM_CHARS:
        raise _LimitError(
            f"OpenQASM text length {len(qasm)} exceeds limit of {MAX_QASM_CHARS} characters"
        )
    if re.search(r'\binclude\b(?!\s*"(?:qelib1|stdgates)\.inc"\s*;)', qasm):
        raise ValueError("Only standard gate includes are allowed")
    if re.search(r"\bOPENQASM\s+3\b", qasm):
        try:
            circuit = qasm3.loads(qasm)
        except ImportError as exc:
            raise ValueError("Install qiskit-qasm3-import to load OpenQASM 3") from exc
    else:
        circuit = qasm2.loads(qasm, include_path=(), custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)

    if circuit.num_qubits > MAX_QUBITS:
        raise _LimitError(
            f"Circuit width {circuit.num_qubits} exceeds limit of {MAX_QUBITS} qubits"
        )
    expanded = _expanded_gate_count(circuit, cap=MAX_EXPANDED_GATES)
    if expanded > MAX_EXPANDED_GATES:
        raise _LimitError(
            f"Expanded gate count exceeds limit of {MAX_EXPANDED_GATES} gates"
        )
    return circuit


def verify_equivalence(qasm_a: str, qasm_b: str) -> dict[str, Any]:
    """Check two equal-width, measurement-free OpenQASM circuits using QCEC.

    Limits: at most 200,000 QASM characters, 24 qubits, and 200,000 expanded gates
    per circuit. Returns ``{"ok": false, "error": "..."}`` if a limit or parse check fails.
    """
    from .verify import check_equivalence

    try:
        circ_a = _read_qasm(qasm_a)
        circ_b = _read_qasm(qasm_b)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
    return check_equivalence(circ_a, circ_b).to_dict()


def draw_circuit(qasm: str | None = None, intent: dict | None = None) -> str | dict[str, Any]:
    """Draw OpenQASM or the logical circuit of a validated intent as text.

    Limits for OpenQASM inputs: at most 200,000 characters, 24 qubits, and
    200,000 expanded gates. Exceeding a limit returns ``{"ok": false, "error": "..."}``.
    """
    if (qasm is None) == (intent is None):
        raise ValueError("Supply either qasm or intent")
    if qasm is not None:
        try:
            circuit = _read_qasm(qasm)
        except _LimitError as exc:
            return {"ok": False, "error": str(exc)}
    else:
        i = checked_intent(intent)
        mod = supported_designs()[i.design]
        resolve = getattr(mod, "resolve_params", None)
        circuit = mod.build(dict(resolve(dict(i.params))) if resolve else i.params)
    from .diagram import draw_text

    return draw_text(circuit)


def minimize_oracle(on_set: list[int], n: int,
                    dc_set: list[int] | None = None) -> dict[str, Any]:
    """Minimize Boolean minterms with optional don't-cares; report the optimality status.

    Limit: ``n`` must be an integer with ``1 <= n <= 12``. Returns
    ``{"ok": false, "error": "..."}`` on invalid inputs or unavailable optimizer.
    """
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_ORACLE_VARS:
        return {
            "ok": False,
            "error": f"n must be an integer between 1 and {MAX_ORACLE_VARS} (got {n!r})",
        }
    try:
        from .optimize.cubecover import minimize
    except ImportError:
        return {"ok": False, "error": "Oracle minimization is not available in this build."}
    try:
        return {"ok": True, **asdict(minimize(on_set, n, dc_set or []))}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main() -> None:
    """Serve the local agent over stdio using the installed MCP SDK."""
    try:
        try:
            from mcp.server import MCPServer
        except ImportError:
            from mcp.server.fastmcp import FastMCP as MCPServer
    except ImportError as exc:
        raise SystemExit("Install the MCP extra with: pip install 'qtm_synth[mcp]'") from exc
    server = MCPServer("qtm-synth")
    for fn in (list_designs, parse_intent, explain_intent, synthesize,
               verify_equivalence, draw_circuit, minimize_oracle):
        server.add_tool(fn)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
