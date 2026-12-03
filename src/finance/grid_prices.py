"""Cambium CAISO regional capture-price scenarios for project valuation."""

from bisect import bisect_right
import csv
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path


SCENARIOS = ("Mid-case", "Low renewable energy cost", "High demand growth")
MODEL_YEARS = (2025, 2030, 2035, 2040, 2045, 2050)
SOURCE_URL = "https://scenarioviewer.nlr.gov/?project=5c7bef16-7e38-4094-92ce-8b03dfa93380"


@dataclass(frozen=True)
class GridPriceScenario:
    name: str
    points: tuple[tuple[int, Decimal], ...]
    source: str = "Cambium"

    @property
    def label(self) -> str:
        return f"{self.source} · {self.name}"

    def annual_prices(self, first_year: int, operating_years: int) -> tuple[Decimal, ...]:
        years, values = zip(*self.points, strict=True)
        if not years[0] <= first_year <= years[-1]:
            raise ValueError(f"Choose a first operating year between {years[0]} and {years[-1]} for {self.source}.")
        prices = []
        for year in range(first_year, first_year + operating_years):
            next_index = bisect_right(years, year)
            if next_index == len(years):
                prices.append(values[-1])
            else:
                left, right = years[next_index - 1], years[next_index]
                low, high = values[next_index - 1], values[next_index]
                prices.append(low + (high - low) * (year - left) / (right - left))
        return tuple(prices)


def verified_table(table: Path) -> bytes:
    manifest = json.loads(table.with_suffix(".json").read_text())
    data = table.read_bytes()
    if sha256(data).hexdigest() != manifest["output_sha256"]:
        raise ValueError(f"Checksum mismatch for {table.name}.")
    return data


def load_grid_prices(root: Path) -> dict[str, GridPriceScenario]:
    data = verified_table(root / "reports" / "cambium_solar_capture.csv")
    groups: dict[str, list[tuple[int, Decimal]]] = {}
    for row in csv.DictReader(io.StringIO(data.decode())):
        price = Decimal(row["capture_price_2025_usd_per_mwh"])
        if not price.is_finite():
            raise ValueError("Cambium capture prices must be finite.")
        groups.setdefault(row["scenario"], []).append((int(row["year"]), price))
    if set(groups) != set(SCENARIOS) or any(
        tuple(year for year, _ in points) != MODEL_YEARS for points in groups.values()
    ):
        raise ValueError("Cambium is missing one or more scenario years.")
    return {name: GridPriceScenario(name, tuple(groups[name])) for name in SCENARIOS}
