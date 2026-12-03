---
name: financial-modeling
description: Replay a Phase 2 investment case and explain solar and storage cash flow, payback, debt coverage, and risk sensitivities.
---

# Financial modeling

1. Confirm the asset size in MW AC, first operating year, price path, offtake term and share, installed and operating costs, financing, and currency basis. Record which values are sourced and which are scenario assumptions.
2. Run `python -m advisory.tools.replay_case --case PATH --verify` for an existing case or `--example` for the pilot. Add `--output-dir PATH` for a case snapshot, cash-flow CSV, sensitivity CSV, and memo. Set up changes using the [Python API](../../../../docs/P2_INVESTMENT_API.md) and save each variation separately.
3. Reconcile the first operating year from exported MWh, sales, and fixed operating costs. Explain project and equity returns separately. Read minimum debt coverage only when the model schedules debt service. Keep simple payback distinct from NPV.
4. Link the modeled decision and most important sensitivity to the snapshot. Identify the input an analyst would verify first. Record changes to tax, storage revenue, or interconnection assumptions before rerunning.

Use [the case register](../../../../docs/P2_SOLAR_CASE.md) for the supported economics and limitations.
