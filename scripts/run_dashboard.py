"""Start the local M2/M3 dashboard. Ctrl+C stops it; no publishing is performed."""

from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root=Path(__file__).resolve().parents[1]
    print("Open http://127.0.0.1:8501 in your browser. Ctrl+C stops the dashboard.",flush=True)
    try:
        raise SystemExit(subprocess.call([sys.executable,"-m","streamlit","run",str(root/"app.py"),
                                         "--server.address=127.0.0.1","--server.headless=true",
                                         "--browser.gatherUsageStats=false"],cwd=root))
    except KeyboardInterrupt:
        pass
