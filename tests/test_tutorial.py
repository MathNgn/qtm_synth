"""Tests for the executed tutorial notebook and its Markdown export."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

REPO = Path(__file__).resolve().parents[1]
TUTORIAL_NB = REPO / "tutorials" / "01_english_to_certified_circuit.ipynb"
TUTORIAL_MD = REPO / "tutorials" / "01_english_to_certified_circuit.md"
MAX_NOTEBOOK_BYTES = 1_500_000


def test_committed_tutorial_has_clean_outputs() -> None:
    """Fast check: the committed notebook has outputs on every code cell and no errors."""
    assert TUTORIAL_NB.exists(), f"missing {TUTORIAL_NB}"
    assert TUTORIAL_MD.exists(), f"missing {TUTORIAL_MD}"
    assert TUTORIAL_NB.stat().st_size <= MAX_NOTEBOOK_BYTES, "tutorial notebook exceeds 1.5 MB"

    nb = nbformat.read(TUTORIAL_NB, as_version=4)
    code_cells = [c for c in nb.cells if c.cell_type == "code"]
    assert code_cells, "tutorial notebook has no code cells"

    for idx, cell in enumerate(code_cells):
        outputs = cell.get("outputs", [])
        assert outputs, f"code cell {idx} has no saved outputs"
        errors = [o for o in outputs if o.get("output_type") == "error"]
        assert not errors, f"code cell {idx} contains an error output: {errors}"


@pytest.mark.slow
def test_execute_tutorial_from_clean_copy() -> None:
    """Execute the tutorial notebook from scratch in a clean copy and fail on any cell error."""
    nb = nbformat.read(TUTORIAL_NB, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None

    bin_dir = str(Path(sys.executable).resolve().parent)
    prev_path = os.environ.get("PATH")
    os.environ["PATH"] = bin_dir + os.pathsep + (prev_path or "")
    try:
        client = NotebookClient(
            nb,
            timeout=180,
            kernel_name="python3",
            resources={"metadata": {"path": str(TUTORIAL_NB.parent)}},
        )
        client.execute()
    finally:
        if prev_path is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = prev_path

    for idx, cell in enumerate(c for c in nb.cells if c.cell_type == "code"):
        outputs = cell.get("outputs", [])
        assert outputs, f"executed code cell {idx} produced no output"
        errors = [o for o in outputs if o.get("output_type") == "error"]
        assert not errors, f"executed code cell {idx} failed: {errors}"
