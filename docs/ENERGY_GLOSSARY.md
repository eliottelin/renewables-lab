# Energy-market glossary

Task: **P1-M1-T01** · Reviewed in tutoring and confirmed by the student.

| Term | Meaning and connection to this project |
|---|---|
| **ISO — Independent System Operator** | An organization that coordinates grid operations and operates wholesale electricity markets. We study the California Independent System Operator, **CAISO**. |
| **LMP — Locational Marginal Price** | The marginal cost of serving an additional increment of electricity demand at a specific location and time, expressed in **$/MWh**. It combines system energy, transmission congestion, and marginal transmission-loss components. Congestion and loss components can be positive or negative. Example: $30 + $12 + $2 = **$44/MWh**. |
| **Node vs hub** | A node is a specific modeled pricing location on the grid. A hub aggregates prices from a defined group of nodes using its specified methodology. Our benchmark uses the **SP15 hub**; a plant's own node price can differ. Hub aggregation across locations is distinct from capture-price weighting over time. |
| **Day-ahead vs real-time** | The day-ahead market schedules electricity for next-day delivery. The real-time market adjusts for conditions closer to delivery. The existing day-ahead position still matters financially when real-time deviations occur. This project uses **day-ahead prices**. |
| **MW vs MWh** | **MW** measures power, the rate of producing energy; **MWh** measures energy over an interval. For constant power, MWh = MW × hours. At 120 MW for five minutes: 120 × (5/60) = **10 MWh**. Apply this to source observations only after checking whether they represent interval averages or instantaneous readings. |
| **Capture price** | The average electricity price weighted by generation over the chosen period: **sum(MWh × $/MWh) / sum(MWh)**. It can describe a plant or a fleet. With 10 MWh at $60/MWh and 30 MWh at $20/MWh, value is $1,200 and energy is 40 MWh, giving **$30/MWh**. Capture price is undefined when total generation is zero. |
| **Curtailment** | A reduction in generation below the available output, for example because of a grid constraint. If available power is 100 MW but actual output is restricted to 70 MW for one hour, **30 MWh of potential generation** is forgone. For solar, curtailed potential generally is not extracted as electricity. |

## Project boundaries

We combine **CAISO-wide generation with SP15 day-ahead prices**. This is an illustrative market-value benchmark. A plant's location, generation pattern, and contract can produce different revenue. MW readings must be converted into interval MWh before weighting hourly prices; timezone and daylight-saving alignment must be checked.

Battery energy storage systems (**BESS**) can sometimes absorb solar output that would otherwise be curtailed and discharge it later. Charging power, available energy capacity, connection constraints, and energy losses limit this benefit. Battery modeling remains an optional later extension.

## Sources

- [CAISO price definitions and components](https://www.caiso.com/todays-outlook/prices).
- [CAISO on storage and the evolving grid](https://www.caiso.com/about/our-business/managing-the-evolving-grid).
- [EIA on renewable curtailment and battery storage](https://www.eia.gov/todayinenergy/detail.php?id=65364).
- [Research on photovoltaic curtailment controls](https://doi.org/10.1049/iet-rpg.2019.1003).
- [Project scope and capture-price method](PRD.md).
