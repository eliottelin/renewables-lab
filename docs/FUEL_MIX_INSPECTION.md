# Single-day CAISO fuel-mix inspection

Task: **P1-M1-T02** · Date requested: **2025-06-01**

## Evidence

The student ran `CAISO().get_fuel_mix("2025-06-01")` and inspected `.head()`, `.columns.tolist()`, `.dtypes`, and `.shape` in their Python session. The initial T02 observations below were student-reported. Subsequent independent retrieval during M1 pipeline work is recorded separately below.

| Item | Reported observation |
|---|---|
| Shape | 288 rows × 16 columns |
| Generation fields | Solar and wind fields present; exact capitalization was not captured in a pasted column list |
| Time spacing | Student reported approximately five minutes; installed method documentation specifies five-minute intervals |
| Timestamp offset | Student reported `07:00`; sign and full timezone dtype were not supplied. A displayed `-07:00` would mean UTC minus seven hours, not a complete timezone identifier. |

288 rows agrees with 24 × 60 / 5 for a 24-hour day. Row count alone does not establish that every interval is present exactly once. The complete 16-column schema, exact dtypes, timezone name, interval boundaries, and missing/duplicate checks have not been independently recorded.

## Units and downstream limits

Treat fuel-mix output as power in **MW**, not energy in MWh. Confirm source definitions and whether observations are interval averages or instantaneous readings before integrating. If an observation represents constant or average power for five minutes, its interval energy is MW × (5/60) MWh. Hourly price alignment and integration belong to P1-M1-T06; broader quality checks belong to P1-M1-T07.

Preserve timezone-aware timestamps. A June offset cannot establish daylight-saving behavior for other dates. Source compatibility and unit definitions will be verified in P1-M1-T04. No price merge, conversion, or expanded download was performed in this task.

## Subsequent M1 verification

Independent live retrieval confirmed the June 1 shape and exact field names `Solar` and `Wind`. The raw fuel fields are `Time`, `Solar`, `Wind`, `Geothermal`, `Biomass`, `Biogas`, `Small hydro`, `Coal`, `Nuclear`, `Natural Gas`, `Large Hydro`, `Batteries`, `Imports`, and `Other`. The library's two added interval endpoints explain the 16-column result; it also normalizes `Small hydro` capitalization.

The live inspection reported timezone `US/Pacific` and five-minute interval durations and start spacing. The saved pipeline uses the equivalent `America/Los_Angeles` zone and stores alignment timestamps in UTC. Raw source bytes and provenance are now cached under `data/raw/caiso/fuel/`. See [DATA_METHOD.md](DATA_METHOD.md) and the generated range reports for the subsequent month/year coverage, negative readings, and actual DST source limitations. These follow-up checks resolve the earlier missing field-name and timezone evidence; they do not prove source vintage or boundary labeling conventions.
