"""Task P1-M0-T03: confirm local Python and the core package installations."""
import sys
from importlib.metadata import PackageNotFoundError, version

PACKAGES = ["pandas", "numpy", "matplotlib", "pyarrow", "jupyterlab", "pytest", "gridstatus"]
print(f"Python: {sys.version.split()[0]}")
if sys.version_info < (3, 11):
    print("ERROR: Python 3.11+ is required for current gridstatus.")
    raise SystemExit(1)
missing = []
for name in PACKAGES:
    try:
        print(f"{name}: {version(name)}")
    except PackageNotFoundError:
        missing.append(name)
        print(f"{name}: NOT INSTALLED")
if missing:
    raise SystemExit(f"Missing packages: {', '.join(missing)}")
print("Environment package check passed. No live market data was downloaded.")
