"""Build the CAISO solar capture-price scenario data from public Cambium 2024 hours."""

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.finance.grid_prices import MODEL_YEARS, SCENARIOS, SOURCE_URL


HOST = "https://scenarioviewer.nlr.gov"
PROJECT = SOURCE_URL.split("project=")[1]
METRICS = {
    "energy_cost": ("Cost: End Use Energy [$/MWh]", "ALL"),
    "utility_pv": ("Generation [MWh]", "Utility-scale PV"),
    "busbar_load": ("Load: Busbar [MWh]", "ALL"),
}
REAL_DOLLAR_FACTOR = 321.943 / 304.702


def source_session() -> requests.Session:
    session = requests.Session()
    page = session.get(HOST + "/", timeout=20)
    page.raise_for_status()
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
    if token is None:
        raise ValueError("Cambium viewer did not return a form token.")
    session.headers.update({"X-CSRFToken": token.group(1), "Referer": HOST + "/"})
    return session


def parse_hourly(raw: bytes, technology: str, year: int) -> pd.Series:
    response = json.loads(raw)
    if "data" not in response:
        raise ValueError(f"Cambium did not return hourly data for {technology}, {year}.")
    block = response["data"]
    index = pd.to_datetime(block["base"]["x"], utc=True)
    layers = block["layers"]
    if len(layers) != 1 or layers[0]["name"] != technology:
        raise ValueError(f"Unexpected Cambium series for {technology}, {year}.")
    values = np.asarray(layers[0]["y"], dtype=float)
    calendar = pd.date_range(f"{year}-01-01", f"{year+1}-01-01", freq="h", tz="UTC", inclusive="left")
    # The viewer can send 8784 axis labels, while Cambium models 8760 paired records.
    model_hours = calendar[calendar.strftime("%m-%d") != "02-29"]
    if (len(values) != 8760 or not np.isfinite(values).all() or
            not (index.equals(calendar) or index.equals(model_hours))):
        raise ValueError(f"Incomplete or invalid Cambium hours for {technology}, {year}.")
    return pd.Series(values, index=model_hours)


def write_atomic(path: Path, content: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(content)
    staged = Path(temporary.name)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def write_table(destination: Path, rows: list[dict], sources: dict[str, str], **metadata) -> None:
    manifest_path = destination.with_suffix(".json")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    output = stream.getvalue().encode()
    manifest = {
        "source": SOURCE_URL, "release": "Cambium 2024", "region": "CAISO, GEA Regions 2023",
        "metrics": METRICS, "cpi_u_annual_average": {"2023": 304.702, "2025": 321.943},
        **metadata, "input_sha256": sources, "output_sha256": sha256(output).hexdigest(),
    }
    if destination.exists() and manifest_path.exists() and destination.read_bytes() == output:
        existing = json.loads(manifest_path.read_text())
        # Tuple metadata becomes a list when serialized as JSON.
        if all(existing.get(key) == value for key, value in json.loads(json.dumps(manifest)).items()):
            return
    manifest["data_prepared_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_atomic(destination, output)
    write_atomic(manifest_path, (json.dumps(manifest, indent=2) + "\n").encode())


def build(offline: bool) -> None:
    raw_dir = ROOT / "data/raw/external/cambium_2024"
    raw_dir.mkdir(parents=True, exist_ok=True)
    destination = ROOT / "reports/cambium_solar_capture.csv"
    manifest_path = destination.with_suffix(".json")
    known_sources = json.loads(manifest_path.read_text())["input_sha256"] if manifest_path.exists() else {}
    session = None
    rows = []
    monthly_rows = []
    sources = {}
    try:
        for scenario in SCENARIOS:
            folder = raw_dir / re.sub(r"[^a-z]+", "_", scenario.lower())
            folder.mkdir(exist_ok=True)
            for year in MODEL_YEARS:
                columns = {}
                for name, (metric, technology) in METRICS.items():
                    path = folder / f"{year}_{name}.json"
                    relative = str(path.relative_to(ROOT))
                    if path.exists():
                        raw = path.read_bytes()
                    elif offline:
                        raise FileNotFoundError(f"Missing cached Cambium input {path.relative_to(ROOT)}")
                    else:
                        if session is None:
                            session = source_session()
                        inputs = {
                            "scenario": scenario, "technology": technology, "technology_type": "Technologies",
                            "location": "CAISO", "location_type": "GEA Regions 2023", "year": str(year),
                            "metric": metric, "scenario_diff": None,
                        }
                        response = session.post(HOST + "/api/load_data/", timeout=45, data={
                            "project_uuid": PROJECT, "inputs": json.dumps(inputs), "x_axis": "interval",
                        })
                        response.raise_for_status()
                        raw = response.content
                    digest = sha256(raw).hexdigest()
                    if relative in known_sources and digest != known_sources[relative]:
                        raise ValueError(f"Cambium source checksum mismatch for {relative}.")
                    columns[name] = parse_hourly(raw, technology, year)
                    if not path.exists():
                        write_atomic(path, raw)
                    sources[relative] = digest
                prices, pv, load = columns["energy_cost"], columns["utility_pv"], columns["busbar_load"]
                if (not prices.index.equals(pv.index) or not prices.index.equals(load.index)
                        or pv.lt(0).any() or pv.sum() <= 0 or load.lt(0).any() or load.sum() <= 0):
                    raise ValueError(f"Cambium price and PV weights cannot be aligned for {scenario}, {year}.")
                value = float((pv * prices).sum() / pv.sum())
                rows.append({
                    "scenario": scenario, "year": year, "hours": len(pv),
                    "utility_pv_mwh": f"{pv.sum():.3f}",
                    "busbar_load_mwh": f"{load.sum():.3f}",
                    "capture_price_2023_usd_per_mwh": f"{value:.8f}",
                    "capture_price_2025_usd_per_mwh": f"{value * REAL_DOLLAR_FACTOR:.8f}",
                })
                # Group by month on the viewer's modeled calendar. The axis labels
                # are UTC-marked and used for pairing, with no civil-time conversion.
                monthly = pd.DataFrame({
                    "utility_pv_mwh": pv,
                    "solar_energy_value_2025_usd": pv * prices * REAL_DOLLAR_FACTOR,
                }).groupby(pd.DatetimeIndex(pv.index).strftime("%m")).sum()
                if monthly.utility_pv_mwh.le(0).any():
                    raise ValueError(f"Missing monthly Cambium solar generation for {scenario}, {year}.")
                for month, stats in monthly.iterrows():
                    monthly_rows.append({
                        "scenario": scenario, "year": year, "month": int(month),
                        "utility_pv_mwh": f"{stats.utility_pv_mwh:.6f}",
                        "solar_energy_value_2025_usd": f"{stats.solar_energy_value_2025_usd:.6f}",
                    })
                print(f"{scenario} {year}: {value * REAL_DOLLAR_FACTOR:.2f} $2025/MWh", flush=True)
    finally:
        if session:
            session.close()

    write_table(destination, rows, sources)
    write_table(
        destination.with_name("cambium_solar_monthly.csv"), monthly_rows,
        {path: checksum for path, checksum in sources.items() if not path.endswith("_busbar_load.json")},
        calendar="Scenario Viewer modeled hours grouped by month, 8760 hours without leap day or DST.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Rebuild from existing raw files.")
    build(parser.parse_args().offline)
