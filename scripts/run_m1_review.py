"""Execute the cached-data M1 notebook and export an HTML reading copy.

Use VS Code's Run Python File in Terminal with the project .venv selected.
No CAISO requests or package installations are made by this script.
"""

import os
from pathlib import Path
import sys
import tempfile

import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter
from jupyter_client import KernelManager


PROJECT = Path(__file__).resolve().parents[1]
NOTEBOOK = PROJECT / "notebooks/01_m1_data_review.ipynb"


def export_html(notebook):
    exporter = HTMLExporter(template_name="lab", embed_images=True)
    html, _ = exporter.from_notebook_node(notebook)
    # nbconvert's bundled CSS omits these standard counterparts.
    html = html.replace(
        "  -moz-appearance: none;\n  -webkit-appearance: none;\n}",
        "  -moz-appearance: none;\n  -webkit-appearance: none;\n  appearance: none;\n}",
    )
    return html.replace(
        "  -webkit-print-color-adjust: exact;\n}",
        "  -webkit-print-color-adjust: exact;\n  print-color-adjust: exact;\n}",
    )


def main():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    with tempfile.TemporaryDirectory(prefix="renewables-m1-") as temporary:
        environment = os.environ.copy()
        for variable, directory in [
            ("MPLCONFIGDIR", "matplotlib"),
            ("IPYTHONDIR", "ipython"),
            ("JUPYTER_RUNTIME_DIR", "jupyter"),
        ]:
            environment[variable] = str(Path(temporary) / directory)
        manager = KernelManager(
            kernel_name="python3", transport="ipc", ip=str(Path(temporary) / "kernel")
        )
        # Use exactly the interpreter running this script, not a global kernel.
        manager.kernel_spec.argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
        manager.connection_file = str(Path(temporary) / "kernel.json")
        client = NotebookClient(
            notebook, km=manager, timeout=120,
            resources={"metadata": {"path": str(PROJECT)}},
        )
        print("Executing M1 notebook with", sys.executable, flush=True)
        try:
            client.execute(env=environment)
        finally:
            if manager.has_kernel:
                manager.shutdown_kernel(now=True)
    nbformat.write(notebook, NOTEBOOK)
    html = export_html(notebook)
    target = PROJECT / "reports/m1_review.html"
    target.write_text(html)
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    errors = [output for cell in code_cells for output in cell.get("outputs", []) if output.output_type == "error"]
    if errors:
        raise RuntimeError("Notebook contains an execution error")
    print(f"Executed {len(code_cells)} code cells without errors.")
    print("Notebook:", NOTEBOOK.relative_to(PROJECT))
    print("Reading copy:", target.relative_to(PROJECT))
    print("Figures: reports/figures/m1/")


if __name__ == "__main__":
    main()
