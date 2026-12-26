---
name: qtm-synth
description: Translate English to a reviewed quantum design intent, confirm parameters, draw and synthesize locally, and report verification through the qtm-synth MCP server.
---

# qtm-synth

Use the local stdio server `python -m qtm_synth.mcp_server` with the project's
`mcp` extra installed. The model may propose only typed intent data, never
Python, gates, QASM, shell commands, or a fabricated verification result.

1. Call `list_designs()`. Use the current schema and aliases, not remembered
   parameter spellings. Decline unsupported requests; do not substitute a
   superficially similar circuit.
2. Call `parse_intent(text)` with the original request. If there are questions,
   ask the user and stop. If authoring the intent yourself, send only fields
   from the schema and omit unspecified defaults.
3. Call `explain_intent(intent)`. Compare the explanation and default notes
   with every requested setting. A valid intent can misrepresent English.
   Resolve discrepancies and confirm ambiguous choices with the user.
4. For a preview, call `draw_circuit(intent=...)`. For compilation, call
   `synthesize(intent=...)` with the reviewed intent. Do not override the
   target or optimization level without permission.
5. Return the actual status, summary and local output directory. Report
   success **only when `ok` is true** (both `certified` and `answer_ok` are
   true). When `certified` and `answer_ok` differ, report both separately —
   for example, Shor `N=15` with base `a=14` lowers and certifies correctly
   (`certified: true`) but yields no nontrivial factors (`answer_ok: false`,
   so `ok: false`). Treat errors, timeouts, missing certificates and
   inconclusive results as failures. Equivalence to the logical circuit does
   not prove the user's specification correct. Do not claim a hardware run.

For existing measurement-free circuits provided by the user, use
`verify_equivalence(qasm_a, qasm_b)` or preview with `draw_circuit(qasm=...)`.
For Boolean minterms, use `minimize_oracle(on_set, n, dc_set)`; distinguish
a successful cover from certified optimality. Never reclassify an unavailable
optimizer as a successful result.

## MCP Input Limits

The MCP server enforces the following caps and returns `{"ok": false, "error": "..."}`
when an input exceeds them:

- OpenQASM text length: at most `200,000` characters (`MAX_QASM_CHARS`)
- Circuit width: at most `24` qubits (`MAX_QUBITS`)
- Fully expanded gate count: at most `200,000` gates (`MAX_EXPANDED_GATES`,
  checked recursively without expanding nested gate definitions)
- Oracle minimization variables: `1 <= n <= 12` (`MAX_ORACLE_VARS`)
