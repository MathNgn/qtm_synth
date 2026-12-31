# English to intent

The front end returns a typed request, not circuit code. Start offline and
check the restatement before asking the deterministic pipeline to build it.

```python
from qtm_synth.nl import parse, explain

result = parse("QAOA for MaxCut on a 5-node ring with 2 layers")
if result.intent is None:
    print(result.questions)
else:
    print(*result.notes, sep="\n")
    print(explain(result.intent))
```

## Rules and limits

The offline rules recognize registered design names and aliases for GHZ,
single-qubit phase estimation, MaxCut QAOA, Grover bit-string search and
Shor order finding for small odd composites ("factor 15 with Shor's
algorithm"; with no number it takes N = 15 and says so; an even, prime
or too-large N comes back as a question, not a circuit).
Try “a five-qubit cat state”, “phase estimation of a T gate with 5 bits
of precision”, “estimate the phase 0.3125 to 4 bits”, or “Grover search
on 3 qubits for 101”. Use a line, grid, heavy hex or all-to-all target;
add “no optimization”, “optimize hard”, “level 3” or “512 shots”.
Explicit assignments such as `n=5 p=2` use the registry's parameter types.
Layer count is `p`; a Grover bit string preserves leading zeroes.

Multiple designs or conflicting targets, unknown assignments, invalid
values and missing Grover marks prompt questions. Only reviewed designs
are exposed. Defaults come from the registry and Intent, and omitted
settings appear in notes. Free prose is not exhaustively parsed: unsupported
modifiers may be missed. Confidence indicates acceptance, not a calibrated
probability. Check the restatement, especially the defaults. A downstream
equivalence check does not test whether the English was understood.

## Rules evaluation

Three request sets have been used. Only the first row of each is a blind
measurement; every later row was measured after the parser was changed in
response to that set.

| Set | When scored | Exact | Correct question | Unneeded question | Silent wrong |
| --- | --- | ---: | ---: | ---: | ---: |
| A. 20 held-out requests by the parser's author ([corpus](../tests/data/nl_requests.json)) | blind | 13 | 0 | 1 | 6 |
| A | after fixes | 17 | 0 | 3 | 0 |
| B. 40 requests by an independent reviewer | blind | 15 | 17 | 2 | 6 |
| B | after fixes | 19 | 19 | 2 | 0 |
| C. 40 requests by a different model that never saw the parser | blind | 13 | 13 | 12 | 2 |
| C | after fixes | 15 | 14 | 10 | 1 |

The development split of the corpus scores 40 of 40
(`python tests/test_nl.py development`).

What the blind rows say: a rules parser of this kind builds something that
was not asked for on roughly 5 to 30 percent of fresh requests until its
guards are extended, and the guards cost unneeded questions. The classes of
silent default found so far, each now a question: a number that never
reaches the intent ("GHZ of size 500"), a negation ("not on a line"), a
scaled count ("5k shots"), a fraction word ("one quarter"), an unsupported
graph shape ("triangle"), a second marked string, a number glued to a unit
("6q"), a setting with an unknown spelling ("opt_level 5"). The one that
remains in set C is a request for Shor's algorithm with no number, which
uses the documented default N=15 and says so in the notes.

The scorers compare the whole validated intent, defaults included. This
tests translation, not compilation and not the accuracy of a language
model. The model-backed path has been exercised with stub and recorded
responses only. Prefer explicit `name=value` settings and read the echoed
intent before trusting a run.

## Replay and models

`parse("GHZ", backend="recorded")` replays a bundled, hand-authored
JSON fixture, not a live model measurement. Keys ignore case, repeated
whitespace and trailing sentence punctuation. Unknown keys produce a
question rather than a network fallback.

Pass `parse(text, backend="llm", complete=my_callable)`, where the callable
takes a prompt string and returns one JSON object as **text**. Without a
callable, set `QTM_SYNTH_LLM_BASE_URL` to the trusted API root including its
version path, `QTM_SYNTH_LLM_MODEL` to the model identifier and optionally
`QTM_SYNTH_LLM_API_KEY` to the bearer credential. The client appends
`/chat/completions`; use HTTPS or loopback HTTP. This sends the request,
schema and repair feedback to that service. Do not submit private data
without permission. The offline tests use fake completions only.

The model receives `intent_schema()` and can return only a JSON intent.
The host supplies the original text; extra fields, duplicate keys and
invalid parameters fail validation. No completion is executed or evaluated.
Invalid responses get two repair attempts by default; set `retries=0`
to disable repair. Exhaustion produces questions, not a guessed intent.
A model can still choose the wrong valid values or supply its own defaults.

## Local agent

Install the `mcp` extra and launch `python -m qtm_synth.mcp_server` over
stdio. See [the agent instructions](../skills/qtm-synth/SKILL.md).
The server uses offline rules for text and writes synthesis output to a
new temporary directory. Copy files you need to keep. Use only with
trusted local clients; resource use is not sandboxed. Existing OpenQASM 2
inputs use Qiskit's parser with no local include path. OpenQASM 3 input
and disk replay use `qiskit-qasm3-import`, installed with the base package.

## Physical assumptions

Numeric phase values are in turns. For radians, divide by 2π before entering
the phase. Explicit radians or degrees prompt a question, as do requests for
negative GHZ, ring hardware or amplitude damping. A MaxCut ring graph is
still allowed: the problem graph and the device connectivity are different.
These checks run before rules, recordings or a model. They are not a general
language verifier. Always review the echoed intent.
