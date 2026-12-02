# Single-day SP15 day-ahead price inspection

Task: **P1-M1-T03** · Delivery date: **2025-06-01**

## Request and observed result

The student supplied the request, retrieval logs, first five rows, and table shape:

```python
from gridstatus import Markets

sp15 = caiso.get_lmp(
    date="2025-06-01",
    market=Markets.DAY_AHEAD_HOURLY,
    locations=["TH_SP15_GEN-APND"],
)
```

- **Requested hub:** `TH_SP15_GEN-APND`, also listed in the installed library's trading-hub configuration.
- **Market:** day-ahead (`market_run_id=DAM` in the logged request).
- **Source:** CAISO OASIS `PRC_LMP`, version 12, requested as CSV within a ZIP archive.
- **Request window:** `20250601T07:00-0000` to `20250602T07:00-0000`, corresponding to the requested local day at UTC−07:00.
- **Retrieval log:** November 26, 2026, 15:22:43–15:22:44; the logger's timezone was not shown. Archive member: `20250601_20250602_PRC_LMP_DAM_20261126_13_22_44_v12.csv`.
- **Observed shape:** **24 rows × 11 columns**.
- **Visible first starts:** 00:00, 01:00, 02:00, 03:00, and 04:00 on June 1, all with `-07:00` offsets. The full timezone dtype and remaining rows were not pasted.

## Schema and units

Inspection of the installed transformation identifies these output columns:

`Time`, `Interval Start`, `Interval End`, `Market`, `Location`, `Location Type`, `LMP`, `Energy`, `Congestion`, `Loss`, `GHG`.

**`LMP` is the total electricity price in $/MWh**, as specified by the project's market-price definition. `Energy`, `Congestion`, and `Loss` are price components, not generation quantities. Do not add components to the total `LMP`. The pasted display hides the LMP values, so no numerical price or component reconciliation is claimed. In particular, a visible negative `Loss` component does not alone establish a negative total price.

## Access workaround and limits

The initial `get_lmp_day_ahead_hourly` call requested all nodes and was interrupted by the student during a network read. The installed wrapper has no location argument. The older public `get_lmp` method accepts a single hub and succeeded here, but is deprecated in gridstatus 0.37.0. Retain this version-specific workaround for reproducibility; it does not establish why the earlier request stalled.

24 rows and the visible hourly starts match expectations for this non-DST-transition day. Full interval duration, uniqueness, null checks, and numerical component checks remain for later validation. Data were inspected in the student's session; no raw archive was saved by the agent. This is a later retrieval of historical delivery prices, not evidence of the values available at a historical forecast issuance time.

Sources: student-supplied terminal output; installed gridstatus 0.37.0 method implementation; [project price scope](PRD.md); [CAISO price definitions](https://www.caiso.com/todays-outlook/prices).
