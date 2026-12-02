"""Read selected Berkeley Lab reference cells without an Excel dependency."""

import hashlib
import json
import posixpath
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import pandas as pd
import requests

URL = "https://emp.lbl.gov/sites/default/files/2026-10/Utility%20Scale%20Solar%202026%20Edition%20Datafile.xlsx"
SHEET = "Market Value (PV only)"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def reference_file(root: Path, offline=False):
    path = root / "data/raw/external/lbl_utility_scale_solar_2026.xlsx"
    metadata = path.with_suffix(".xlsx.json")
    if not path.exists():
        if offline:
            raise FileNotFoundError("Berkeley Lab workbook not cached; run fetch_m2_inputs.py")
        from datetime import datetime, timezone
        response = requests.get(URL, timeout=(10,60))
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
        metadata.write_text(json.dumps({"url": URL, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                                       "sha256": hashlib.sha256(response.content).hexdigest()}, indent=2))
    if not metadata.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != json.loads(metadata.read_text())["sha256"]:
        raise ValueError("External reference cache checksum mismatch")
    return path


def reference_values(root):
    path = reference_file(root, offline=True)
    with ZipFile(path) as archive:
        strings = ["".join(item.itertext()) for item in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("s:si", NS)]
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet = next(s for s in workbook.findall("s:sheets/s:sheet", NS) if s.attrib["name"] == SHEET)
        identifier = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        rels = {item.attrib["Id"]: item.attrib["Target"] for item in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
        target = rels[identifier]
        target = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/"+target)
        rows = []
        for row in ET.fromstring(archive.read(target)).findall("s:sheetData/s:row", NS):
            cells = {}
            addresses = {}
            for cell in row.findall("s:c", NS):
                value = cell.find("s:v", NS)
                if value is not None:
                    column = "".join(c for c in cell.attrib["r"] if c.isalpha())
                    cells[column] = strings[int(value.text)] if cell.attrib.get("t") == "s" else value.text
                    addresses[column] = cell.attrib["r"]
            if cells.get("B") == "CAISO" and cells.get("C") in {"2024", "2025"}:
                rows.append({"year": int(cells["C"]), "region": "CAISO",
                             "energy_value_2025_usd_per_mwh": float(cells["D"]),
                             "capacity_value_2025_usd_per_mwh": float(cells["E"]),
                             "total_value_2025_usd_per_mwh": float(cells["F"]),
                             "energy_cell": addresses["D"], "capacity_cell": addresses["E"], "total_cell": addresses["F"]})
    if len(rows) != 2:
        raise ValueError("Reference workbook layout changed; inspect rather than guess")
    return pd.DataFrame(rows).sort_values("year")
