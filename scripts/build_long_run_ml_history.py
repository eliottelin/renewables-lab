"""Extract the annual CAISO training series from the checked Berkeley Lab workbook."""

from hashlib import sha256
import json
from pathlib import Path
import posixpath
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.build_project_scenarios import write_atomic
from src.m2_reference import NS, SHEET, URL, reference_file


GENERATION_SHEET = "PV Capacity&Generation by BA"


def regional_rows(archive: ZipFile, name: str, expected_headers: dict[str, str]) -> dict[int, dict[str, float]]:
    strings = ["".join(item.itertext()) for item in
               ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("s:si", NS)]
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    sheet = next(item for item in workbook.findall("s:sheets/s:sheet", NS) if item.attrib["name"] == name)
    identifier = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
    rels = {item.attrib["Id"]: item.attrib["Target"] for item in
            ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
    target = rels[identifier]
    target = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
    rows = {}
    found_header = False
    for row in ET.fromstring(archive.read(target)).findall("s:sheetData/s:row", NS):
        cells = {}
        for cell in row.findall("s:c", NS):
            value = cell.findtext("s:v", namespaces=NS)
            if value is not None:
                column = "".join(c for c in cell.attrib["r"] if c.isalpha())
                cells[column] = strings[int(value)] if cell.attrib.get("t") == "s" else value
        if cells.get("B") == "BA" and cells.get("C") == "Year":
            found_header = all(cells.get(key) == header for key, header in expected_headers.items())
        if cells.get("B") == "CAISO" and cells.get("C", "").isdigit():
            year = int(cells["C"])
            if year in rows:
                raise ValueError(f"Duplicate Berkeley Lab CAISO record for {year} in {name}.")
            rows[year] = {key: float(cells[key]) for key in expected_headers}
    if not found_header or tuple(sorted(rows)) != tuple(range(2012, 2026)):
        raise ValueError(f"Unexpected Berkeley Lab workbook columns or years in {name}.")
    return rows


def main() -> None:
    path = reference_file(ROOT, offline=True)
    with ZipFile(path) as archive:
        energy = regional_rows(archive, SHEET, {"D": "Energy Value ($ 2025/MWh)"})
        generation = regional_rows(archive, GENERATION_SHEET, {
            "I": "UPV Delivered Generation", "J": "UPV Curtailment", "N": "Annual Naked Load",
        })
    rows = []
    for year in sorted(energy):
        delivered, curtailed, load = (generation[year][key] for key in ("I", "J", "N"))
        if not 0 < delivered < load or curtailed < 0:
            raise ValueError(f"Invalid CAISO annual energy in {year}.")
        rows.append({
            "year": year,
            "reported_energy_value_2025_usd_mwh": energy[year]["D"],
            "utility_pv_delivered_mwh": delivered,
            "utility_pv_curtailed_mwh": curtailed,
            "annual_naked_load_mwh": load,
        })
    output = pd.DataFrame(rows).to_csv(index=False, lineterminator="\n").encode()
    destination = ROOT / "reports/long_run_ml_history.csv"
    manifest = {
        "source": URL, "region": "CAISO", "sheets": [SHEET, GENERATION_SHEET],
        "input_sha256": sha256(path.read_bytes()).hexdigest(), "output_sha256": sha256(output).hexdigest(),
    }
    write_atomic(destination, output)
    write_atomic(destination.with_suffix(".json"), (json.dumps(manifest, indent=2) + "\n").encode())
    print(f"Built {len(rows)} annual CAISO records in {destination.relative_to(ROOT)}.")


if __name__ == "__main__":
    main()
