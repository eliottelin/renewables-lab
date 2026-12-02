"""P1-M1-T04: inspect one day's source tables without merging or converting.

Run with VS Code's Run Python File button or:
    .venv/bin/python scripts/inspect_sources.py
"""

from importlib.metadata import version

from gridstatus import CAISO, Markets


DATE = "2025-06-01"
HUB = "TH_SP15_GEN-APND"


def describe_table(name, table):
    """Display the schema and time information; preserve timezone-aware values."""
    print(f"\n{name}: {table.shape[0]} rows, {table.shape[1]} columns")
    print("Columns:", table.columns.tolist())
    print(table.dtypes.to_string())
    print(table.head().to_string(index=False))
    starts = table["Interval Start"]
    print("Timezone:", starts.dt.tz)
    print("First / last interval start:", starts.min(), "/", starts.max())
    print("Interval durations:", (table["Interval End"] - starts).unique())
    print("Spacing between starts:", starts.sort_values().diff().dropna().unique())


def main():
    print(f"Inspecting {DATE}; gridstatus {version('gridstatus')}", flush=True)
    caiso = CAISO()

    print("Requesting fuel mix...", flush=True)
    fuel_mix = caiso.get_fuel_mix(DATE)
    describe_table("Fuel mix (power in MW)", fuel_mix)
    print("Benchmark generation fields: Solar and Wind, each used separately.")
    print("Do not add hybrid components, renewable totals, batteries, or imports.")

    print(f"\nRequesting day-ahead prices for {HUB} only...", flush=True)
    # Version-specific fallback: the per-dataset method in gridstatus 0.37.0
    # requests all nodes. This older public method allows one hub but is deprecated.
    # Its network request has no timeout; Ctrl+C stops it if the service stalls.
    prices = caiso.get_lmp(
        date=DATE,
        market=Markets.DAY_AHEAD_HOURLY,
        locations=[HUB],
    )
    describe_table("SP15 day-ahead prices ($/MWh)", prices)
    print("Returned locations:", prices["Location"].unique())
    print("Total price field: LMP. Do not add its components to LMP.")

    print("\nInterpretation: CAISO-wide output paired with one hub is a proxy.")
    print("Five-minute MW must become hourly MWh before weighting hourly prices.")
    print("No merging, energy conversion, capture-price calculation, or files written.")


if __name__ == "__main__":
    main()
