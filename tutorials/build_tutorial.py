#!/usr/bin/env python3
"""Execute tutorials/01_english_to_certified_circuit.ipynb and export Markdown.

Keeping the executed notebook and its Markdown twin generated from the same
script prevents prose, code, and printed numbers from drifting apart.
"""

from __future__ import annotations

import argparse
import base64
import os
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent
DEFAULT_NB = HERE / "01_english_to_certified_circuit.ipynb"
DEFAULT_MD = HERE / "01_english_to_certified_circuit.md"
IMG_DIR = HERE / "img"


def execute_notebook(nb_path: Path, *, timeout: int = 300) -> tuple[nbformat.NotebookNode, float]:
    """Run every cell of `nb_path` in a fresh python3 kernel from this venv."""
    nb = nbformat.read(nb_path, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None

    # Ensure `python` in the python3 kernelspec resolves to this interpreter's venv.
    env = os.environ.copy()
    bin_dir = str(Path(sys.executable).resolve().parent)
    env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")

    client = NotebookClient(
        nb,
        timeout=timeout,
        kernel_name="python3",
        resources={"metadata": {"path": str(nb_path.parent)}},
    )
    t0 = time.perf_counter()
    prev_path = os.environ.get("PATH")
    os.environ["PATH"] = env["PATH"]
    try:
        client.execute()
    finally:
        if prev_path is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = prev_path
    elapsed = time.perf_counter() - t0
    return nb, elapsed


def export_markdown(nb: nbformat.NotebookNode, md_path: Path, img_dir: Path) -> None:
    """Export an executed notebook to Markdown, saving PNG outputs under `img_dir`."""
    img_dir.mkdir(parents=True, exist_ok=True)
    for old in img_dir.glob("*.png"):
        old.unlink()

    rel_img = os.path.relpath(img_dir, md_path.parent).replace(os.sep, "/")
    lines: list[str] = [
        "<!-- Generated from 01_english_to_certified_circuit.ipynb by tutorials/build_tutorial.py. Do not edit by hand. -->",
        "",
    ]
    img_counter = 0

    for cell in nb.cells:
        if cell.cell_type == "markdown":
            lines.append(cell.source.rstrip())
            lines.append("")
        elif cell.cell_type == "code":
            lines.append("```python")
            lines.append(cell.source.rstrip())
            lines.append("```")
            lines.append("")

            text_buf: list[str] = []

            def flush_text() -> None:
                combined = "".join(text_buf).rstrip("\n")
                text_buf.clear()
                if combined:
                    lines.append("```text")
                    lines.append(combined)
                    lines.append("```")
                    lines.append("")

            for out in cell.get("outputs", []):
                otype = out.get("output_type")
                if otype == "stream":
                    text_buf.append(out.get("text", ""))
                elif otype in ("execute_result", "display_data"):
                    data = out.get("data", {})
                    if "image/png" in data:
                        flush_text()
                        img_counter += 1
                        fname = f"fig_{img_counter:02d}.png"
                        raw = data["image/png"]
                        if isinstance(raw, list):
                            raw = "".join(raw)
                        (img_dir / fname).write_bytes(base64.b64decode(raw))
                        lines.append(f"![Tutorial output {img_counter}]({rel_img}/{fname})")
                        lines.append("")
                    elif "text/plain" in data:
                        txt = data["text/plain"]
                        if isinstance(txt, list):
                            txt = "".join(txt)
                        text_buf.append(txt + "\n")
                elif otype == "error":
                    tb = "\n".join(out.get("traceback", []))
                    text_buf.append(tb + "\n")

            flush_text()

    md_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execute the tutorial notebook and export Markdown.")
    parser.add_argument("--notebook", type=Path, default=DEFAULT_NB)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MD)
    parser.add_argument("--img-dir", type=Path, default=IMG_DIR)
    parser.add_argument("--export-only", action="store_true", help="skip execution and export existing outputs")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)

    if args.export_only:
        nb = nbformat.read(args.notebook, as_version=4)
        elapsed = 0.0
    else:
        nb, elapsed = execute_notebook(args.notebook, timeout=args.timeout)
        nbformat.write(nb, args.notebook)

    export_markdown(nb, args.markdown, args.img_dir)
    size_kb = args.notebook.stat().st_size / 1024.0
    if args.export_only:
        print(f"Exported {args.markdown} ({size_kb:.1f} KiB notebook).")
    else:
        print(f"Executed {args.notebook} in {elapsed:.2f} s ({size_kb:.1f} KiB) and exported {args.markdown}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
