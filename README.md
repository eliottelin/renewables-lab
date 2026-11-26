# Renewables Advisory Lab

Learning-first Python project: historical solar/wind capture values, next-day solar capture-price forecasting, then optional BESS, financial modeling, and agentic advisory.

## The master tracker
Open [ROADMAP.md](ROADMAP.md) for the current task. Work one task ID at a time. Record progress in [PROGRESS_LOG.md](PROGRESS_LOG.md).

## Prerequisites
- VS Code + Python extension + Codex extension (optional but recommended)
- Python 3.11+ (3.12 recommended)
- Git, optional GitHub account

## macOS setup
From the project directory in the VS Code terminal:

```sh
python3 --version
git --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/check_environment.py
```

Then use **Python: Select Interpreter** in VS Code, selecting `./.venv/bin/python`.

For later ML/dashboard milestones (not necessary today):

```sh
python -m pip install -r requirements-ml.txt
```

On Windows, replace activation with `.venv\\Scripts\\activate` (PowerShell may require activation policy adjustment).

## Layout
- `data/raw`: original data downloads (ignored by Git)
- `data/processed`: validated hourly datasets (ignored by Git)
- `notebooks`: exploratory analysis
- `src`: reusable data and modeling functions
- `tests`: automated tests
- `scripts`: environment/data utilities
- `reports`: tables and figures
- `docs`: PRD, methods and reference notes
- `AGENTS.md`: learning-first instructions for Codex

## First exploratory data call — do this only in P1-M1-T02
```python
from gridstatus import CAISO
caiso = CAISO()
fuel_mix = caiso.get_fuel_mix("2025-06-01")
print(fuel_mix.head())
print(fuel_mix.columns.tolist())
```

The published gridstatus library supports these method calls, but live success depends on the CAISO source, network access and installed version. Inspect returned schema before writing transformations.

## Git starter commands (P1-M0-T05)
```sh
git init
git add .
git commit -m "Initialize learning-first renewables advisory lab"
```

If Git requests name/email configuration, set these locally first. Create your own GitHub repository when ready, then connect and push using GitHub's instructions.

## Data/reproducibility policy
Do not commit raw data, secrets or private internship/client information. Always document units, timezone, source, retrieval date, missing data, methodological assumptions and forecast leakage controls. Never represent this as a validated project-level investment tool.
