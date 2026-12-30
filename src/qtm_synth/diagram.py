"""Diagrams: circuit drawings, the target graph, and the pipeline as a flowchart."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from qiskit import QuantumCircuit

MAX_PNG_GATES = 600
MAX_TEXT_GATES = 1500


def draw_text(circuit: QuantumCircuit, *, fold: int = 100) -> str:
    """Plain-text drawing.  Long circuits are summarised instead of drawn."""
    size = circuit.size()
    if size > MAX_TEXT_GATES:
        return f"(circuit has {size} gates on {circuit.num_qubits} qubits; too long to draw as text)"
    return str(circuit.draw(output="text", fold=fold, idle_wires=False))


def draw_png(circuit: QuantumCircuit, path: str | Path, *, fold: int = 40) -> Path | None:
    """Matplotlib drawing saved as PNG.  Returns None if the circuit is too long or matplotlib is missing."""
    if circuit.size() > MAX_PNG_GATES:
        return None
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    p = Path(path)
    fig = circuit.draw(output="mpl", fold=fold, idle_wires=False)
    fig.savefig(p, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return p


def draw_target_png(edges: list[list[int]], n: int, path: str | Path, *, initial: list[int] | None = None,
                    title: str = "") -> Path | None:
    """The coupling graph; node labels show which logical qubit starts where."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import networkx as nx
    except ImportError:
        return None
    g = nx.Graph()
    g.add_nodes_from(range(n))
    g.add_edges_from([tuple(e) for e in edges])
    pos = nx.kamada_kawai_layout(g) if n > 2 else nx.spring_layout(g, seed=1)
    labels = {w: f"p{w}" for w in range(n)}
    if initial is not None:
        for q, w in enumerate(initial):
            labels[w] = f"p{w}\nq{q}"
    fig, ax = plt.subplots(figsize=(max(4.0, 0.7 * n), max(3.0, 0.5 * n)))
    nx.draw_networkx(g, pos, ax=ax, labels=labels, node_color="#dbe7f3", edgecolors="#2f5d8a",
                     node_size=1100, font_size=8, width=1.6, edge_color="#2f5d8a")
    ax.set_title(title or "target coupling graph (p = physical wire, q = logical qubit at start)", fontsize=9)
    ax.margins(0.2)
    ax.axis("off")
    p = Path(path)
    fig.savefig(p, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return p


def _mark(ok: Any) -> str:
    return "pass" if ok else "FAIL"


def pipeline_mermaid(summary: dict[str, Any]) -> str:
    """Mermaid flowchart of one run: English, intent, logical circuit, each stage with its verdict."""
    lines = ["flowchart TD"]
    intent = summary.get("intent", {})
    text = (intent.get("source_text") or "").replace('"', "'")
    if text:
        lines.append(f'  E["English: {text[:70]}"] --> I')
    lines.append(f'  I["Intent: {intent.get("design", "?")} on {intent.get("target", "?")}, level {intent.get("opt_level", "?")}"] --> L')
    ref = summary.get("reference_check", {})
    lm = summary.get("metrics", {}).get("logical", {})
    lines.append(f'  L["Logical circuit: {lm.get("qubits", "?")} qubits, {lm.get("gates", "?")} gates"]')
    lines.append(f'  L -. "reference check: {_mark(ref.get("ok"))}" .-> R["Classical reference"]')
    prev = "L"
    for k, st in enumerate(summary.get("stages", [])):
        node = f"S{k}"
        m = st.get("metrics_out", {})
        kept = "" if st.get("kept", True) else " (not kept)"
        lines.append(f'  {node}["{st["name"]}{kept}: {m.get("two_qubit_gates", "?")} two-qubit gates, depth {m.get("depth", "?")}"]')
        verdict = st.get("check", {}).get("verdict", st.get("error", "error"))
        lines.append(f'  {prev} -- "{verdict}" --> {node}')
        if st.get("kept", True) and st.get("ok"):
            prev = node
    e2e = summary.get("end_to_end", {}).get("check", {})
    lines.append(f'  {prev} --> C["Certificate: {summary.get("verdict", "?")}"]')
    lines.append(f'  L -. "end to end: {e2e.get("verdict", "not run")}" .-> C')
    quality = summary.get("quality_check", {})
    if quality.get("ran"):
        lines.append(f'  L -.-> Q["Expected cut beats random: {_mark(quality["ok"])}"]')
    sim = summary.get("simulation") or {}
    if sim.get("ran"):
        lines.append(f'  {prev} --> M["Simulation: {sim.get("shots", "?")} shots, answer {_mark(sim.get("interpretation", {}).get("ok"))}"]')
    return "\n".join(lines) + "\n"
