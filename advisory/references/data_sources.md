# Public data sources

## Sources already used by the tools

| Source | Use | Access and evidence |
|---|---|---|
| [CAISO OASIS](https://oasis.caiso.com/mrioasis/logon.do) | Day-ahead hub prices for capture-price analysis and historical screening. | The [acquisition script](../../scripts/build_dataset.py) saves the raw responses and request metadata. The advisory market tool reads validated hourly tables and identifies their source manifests. |
| [CAISO Today's Outlook](https://www.caiso.com/todays-outlook/supply) | Fuel mix and system demand context. | The pipeline saves source CSVs and integrates five-minute fuel mix MW into MWh before hourly alignment. The broader multi-hub and demand coverage comes from the original market bundle. |
| [NOAA HRRR](https://registry.opendata.aws/noaa-hrrr-pds/) | Historical weather forecasts and weather features for tomorrow's forecast. | [Live forecast method](../../docs/LIVE_FORECAST.md). Preserve issue time and valid time. The training features and archived source files support different uses. |
| [EIA Short-Term Energy Outlook archive](https://www.eia.gov/outlooks/steo/outlook.php) | Dated gas, electricity sales and hydro projections for historical forecast comparisons. | Use only editions published before the forecast issue date. [Market-context backtest](../../docs/FORECAST_EXPANSION.md#f3--market-context) |
| [EIA Electric Power Monthly back issues](https://www.eia.gov/electricity/monthly/backissues.php) | Historically reported plans for California solar capacity additions. | Use Table 6.5 from a dated edition available before the forecast. The scheduled nameplate MW can change in future issues. [Planned-additions test](../../docs/FORECAST_EXPANSION.md#planned-solar-additions) |
| [Berkeley Lab Utility-Scale Solar](https://emp.lbl.gov/utility-scale-solar/) | Installed costs, capacity factors, PPA and market-value comparisons, and annual CAISO energy-value history for long-run ML. | Cite the workbook edition, project vintage, units, and region. The cached workbook and annual training input have separate checksums. |
| [NLR Cambium](https://www.nlr.gov/analysis/cambium) | Annual solar-share and price drivers, plus solar-weighted monthly profiles. | The [case guide](../../docs/P2_SOLAR_CASE.md#forecast-project-years) gives the release, scenario names, and 2050 horizon. Use these as modeled scenarios. |
| [Annual Technology Baseline](https://atb.nlr.gov/electricity/2025/) | PV and battery technical and cost benchmarks. | Cite the edition and technology, and keep the benchmark basis distinct from a project quote. [Case assumption register](../../docs/P2_SOLAR_CASE.md#project-assumptions) |

## Sources to consult for a specific case

| Source | Use |
|---|---|
| [Grid Status MCP](https://docs.gridstatus.io/developers/ai-agents/mcp-server) | Optional market research and cross-checks in Codex. Cite the original source. Verify that any timestamp used for a backtest reflects the version actually available by the forecast cutoff. |
| [EIA open data](https://www.eia.gov/opendata/) | U.S. power-sector and fuel-price context, depending on the question. The API needs a key and bulk files are also available. |
| [Berkeley Lab Queued Up](https://emp.lbl.gov/queues/) and the relevant grid operator | Interconnection trends and the underlying project record. Identify the queue ID and confirm the operator's current status. |
| [California CEQAnet](https://ceqanet.lci.ca.gov/) and the local permitting authority | Environmental review and permitting records for an identified California site. Verify the issuing authority, status, and record date. |
| [IRS clean electricity guidance](https://www.irs.gov/pub/irs-drop/n-25-42.pdf) | Federal solar credit timing questions. Verify applicable guidance and project evidence before treating a credit as an investment assumption. |

Record the source URL or file, publication date, retrieval date, units, and the value or claim supported. Keep as-of dates with forecasts and regulatory findings. The first row's market price and the second row's resource profile form an illustrative benchmark.
