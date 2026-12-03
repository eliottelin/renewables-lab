# Renewables advisory toolkit

Open the Renewables repository in Codex. Start a thread for the case and point it to [the workspace instructions](AGENTS.md) and your case files. For example, “Read advisory/AGENTS.md. Answer the SP15 market brief in advisory/examples/briefs.md.”

## Roles

```mermaid
flowchart TD
    Analyst["Analyst · gives brief and approves"] --> Lead["Case lead"]
    Analyst --> Reviewer["Independent reviewer"]
    Lead --> Market["Market analyst"]
    Lead --> Finance["Finance analyst"]
    Lead --> Development["Development analyst"]
    Lead --> Presentation["Presentation lead"]
    Lead -->|Case and sources| Reviewer
    Reviewer -->|Findings| Lead
```

Codex can read these `AGENT.md` role briefs. The case lead uses only the specialists the task needs. An independent review can run in a separate thread against the saved evidence and results.

| Role | Handoff |
|---|---|
| [Case lead](agents/case-lead/AGENT.md) | Turns the brief into the right assignment and assembles the packet. |
| [Market analyst](agents/market-analyst/AGENT.md) | Supplies a dated, scoped price benchmark or scenario. |
| [Finance analyst](agents/finance-analyst/AGENT.md) | Replays the case and explains the cash-flow and risk drivers. |
| [Development analyst](agents/development-analyst/AGENT.md) | Finds permitting and interconnection evidence and flags delivery risks. |
| [Presentation lead](agents/presentation-lead/AGENT.md) | Produces the memo or MBB-style deck from the reviewed case. |
| [Independent reviewer](agents/reviewer/AGENT.md) | Cross-checks numbers, assumptions, and sources and records findings. |

## Skills

| Skill | Use |
|---|---|
| [Market analysis](.agents/skills/market-analysis/SKILL.md) | Explain capture price, compare hubs, or prepare a dated market benchmark. |
| [Financial modeling](.agents/skills/financial-modeling/SKILL.md) | Run a solar or storage case and interpret returns and sensitivities. |
| [Permitting research](.agents/skills/permitting-research/SKILL.md) | Trace public site, permitting, and interconnection records. |
| [Investment diligence](.agents/skills/investment-diligence/SKILL.md) | Check evidence and explain what could change the investment decision. |
| [Analyst communication](.agents/skills/analyst-communication/SKILL.md) | Shorten a draft while keeping the evidence and important qualifications. |
| [MBB slides](.agents/skills/mbb-slides/SKILL.md) | Build editable consulting slides with sourced exhibits and presenter notes. |
| [Create advisory capability](.agents/skills/create-advisory-capability/SKILL.md) | Add and test a new skill, tool, or role. |

`.agents/skills/` is the Codex discovery path for skills. Start with `advisory/` as the working directory for automatic discovery, or use the linked files from the repository root. `agents/` holds the role briefs. Codex custom subagent configuration uses TOML under `.codex/agents/`. [Codex skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)

## Tools

Run these from the repository root with the project virtual environment.

```sh
.venv/bin/python -m advisory.tools.market_brief --example
.venv/bin/python -m advisory.tools.market_brief --start 2026-11-30 --end 2026-12-01
.venv/bin/python -m advisory.tools.replay_case --example
.venv/bin/python -m advisory.tools.replay_case --case path/to/investment_case.json --verify
```

`market_brief` prints JSON with period coverage, time-weighted and capture prices, and input provenance. A missing input appears as a coverage gap and an unavailable result as `null`. `replay_case` recomputes the dashboard's export through the same valuation engine. Add `--output-dir` with a new directory to save the assumptions and returns, annual cash flows, sensitivities, and decision memo.

Existing tools also support [CAISO acquisition and offline dataset rebuilds](../scripts/build_dataset.py), [Cambium scenario rebuilds](../scripts/build_project_scenarios.py), and an [editable committee deck for the default case](../scripts/build_investment_briefing.py).

## Evidence and examples

- [Public data register](references/data_sources.md) identifies the market, weather, cost, grid-scenario, and development sources.
- [Pilot briefs](examples/briefs.md) and [reference results](../reports/advisory/pilot_reference.md) give two reproducible examples.
- [Toolkit design](../docs/P3_ADVISORY_TOOLKIT.md) explains the case folder layout and review loop.
- [Upstream references](references/upstream.md) records which ideas came from other toolkits.
