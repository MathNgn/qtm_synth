# Tutorials

This folder contains the introductory walkthrough for `qtm_synth`:

- `01_english_to_certified_circuit.ipynb`: executed Jupyter notebook with saved outputs and inline circuit diagrams.
- `01_english_to_certified_circuit.md`: Markdown version generated directly from the executed notebook, with circuit diagrams saved under `img/`.
- `build_tutorial.py`: script that executes the notebook in a fresh kernel and regenerates the Markdown file so the two cannot drift.

## What you need installed

Install `qtm_synth` with the `draw` extra (for `matplotlib` and `pylatexenc`), plus `nbformat`, `nbclient`, and `ipykernel` (or JupyterLab / Jupyter Notebook) to run the notebook:

```bash
pip install -e ".[draw]"
pip install nbformat nbclient ipykernel
```

If `matplotlib` or `pylatexenc` is absent, the notebook falls back to plain-text circuit drawings via `qtm_synth.diagram.draw_text`.

## How to run it

To re-execute the notebook and regenerate `01_english_to_certified_circuit.md` from the repository root:

```bash
python tutorials/build_tutorial.py
```

To open it interactively in Jupyter:

```bash
jupyter notebook tutorials/01_english_to_certified_circuit.ipynb
```

## Expected run time

Running every cell end to end took 10.7 s to 14.1 s on a 2-CPU Linux machine (Python 3.14, Qiskit 2.6.3, MQT QCEC 3.12.1), including GHZ, 5-bit phase estimation on `heavy_hex`, 5-node ring QAOA, Shor N = 15 (`arith="permutation"`), certificate re-checking, tampering rejection, and Grover with a minimized phase oracle.
