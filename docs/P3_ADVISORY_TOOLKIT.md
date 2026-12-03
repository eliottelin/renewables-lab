# Phase 3 advisory toolkit design

Package a reusable workspace for renewable energy advisory. An analyst should be able to open the workspace with a file-aware agent, give it a brief, and get back the requested work with traceable sources and numbers. A brief can ask for a narrow task, such as benchmarking a power purchase agreement, or a full investment screen with a decision memo.

## What ships

The pilot ships workspace instructions, two public briefs, portable role briefs, and seven skills. The market and investment commands reuse the existing Python engine. [Toolkit index and current org chart](../advisory/README.md)

```text
advisory/
├── README.md                          # Start here and try an example
├── AGENTS.md                          # Shared instructions and skill routing
├── agents/
│   ├── case-lead/AGENT.md             # Take the brief from intake to delivery
│   ├── reviewer/AGENT.md              # Verify sources, inputs and calculations
│   └── …                             # Market, finance, development, presentation
├── .agents/skills/
│   ├── analyst-communication/SKILL.md
│   ├── market-analysis/SKILL.md
│   ├── financial-modeling/SKILL.md
│   ├── permitting-research/SKILL.md
│   ├── investment-diligence/SKILL.md
│   ├── mbb-slides/SKILL.md
│   └── create-advisory-capability/SKILL.md
├── tools/                             # Python entry points into src/
├── references/                        # Source register, conventions, data contracts
└── examples/                          # Public briefs, input snapshots, worked outputs
```

| File or folder | Responsibility |
|---|---|
| `README.md` | Show a new analyst which file to open, how to set up Python, which tasks are supported, and what comes out of each example. |
| `AGENTS.md` | Guide any agent working in the folder. Explain how to select skills, where to put work, and when an assumption requires analyst input. |
| `agents/<role>/AGENT.md` | Describe a role and what it accepts and returns. The lead owns the request and handoffs. The reviewer independently checks the packet and returns specific findings. These files can be opened explicitly in any compatible workspace. |
| `.agents/skills/<name>/SKILL.md` | Explain how to perform one recurring task. Include a precise description for routing, inputs, expected outputs, and the decisions that need subject-matter judgment. Put detailed schemas or examples in supporting references. |
| `tools/` | Run repeatable work such as validating an input case, executing the investment model, and checking a numeric claim against its result. The financial entry point calls the existing Phase 2 functions. |
| `references/` and `examples/` | Maintain shared definitions, dated source links, data contracts, and a few examples with trusted outputs. Each skill points to the material it uses. |

The README and workspace instructions point directly to the files. For the pilot the analyst can start a fresh Codex thread from the repository and point it to the case. The role briefs describe responsibilities while the existing Python functions do the calculations. [Codex and upstream design decisions](../advisory/references/upstream.md)

```mermaid
flowchart LR
    Analyst["Analyst"] -->|Brief and inputs| Lead["Case lead"]
    Lead -->|Select by task| Skills["Skills and public references"]
    Lead -->|Run calculations| Tools["Phase 1 data and Phase 2 Python"]
    Lead -->|Submit evidence and draft| Reviewer["Reviewer"]
    Reviewer -->|Return findings| Lead
    Reviewer -->|Reviewed case packet| Analyst
```

## How the analyst works

1. **Give the agent a task and its inputs.** Point to a brief, a source packet, or a dashboard case export. State the decision or question, the as-of date, and the desired deliverable. For example, “Compare this project's planned PPA with public California benchmarks and identify which terms most affect project NPV.”
2. **Choose the skills the task needs.** A standalone market brief can use market analysis alone. A solar screen uses market analysis, financial modeling and diligence. A draft memo can go straight to the reviewer with the case, sources and calculations attached.
3. **Run the tools and record evidence.** For valuation, validate the saved assumptions and run the same Python functions used in Streamlit. Record the source and basis of each material input. Distinguish observed, modeled and illustrative values, with units and as-of dates. Attach gaps that affect the conclusion.
4. **Review and revise.** Record any review finding against a specific claim or assumption. The analyst can approve a material change, which creates a new run with its own input snapshot and results. Rerun the affected analysis and explain any change in the decision.
5. **Deliver the requested output.** Link its material claims to source records or tool outputs. A full screen includes the memo, case and results snapshot, supporting tables, and review findings.

Use the existing raw and processed data folders for per-case inputs. Put raw public-source files under `data/raw/advisory/<case-id>/` and normalized inputs and checked tables under `data/processed/advisory/<case-id>/`. Each reviewable run lives in `reports/advisory/<case-id>/<run-id>/`. A full investment run can include the following.

| File | Contents |
|---|---|
| `case.json` | Agreed inputs, funding and price basis, and the model results from the Phase 2 engine. |
| `evidence.csv` | Source ID, URL or supplied file, publication or as-of date, evidence location, units, and which claim or input it supports. |
| `cash_flows.csv` and `sensitivities.csv` | Outputs from the existing valuation functions. |
| `decision_memo.md` and `review.md` | Recommendation, principal drivers, reviewer findings, and open diligence. |
| `run_log.jsonl` | Tool calls and result files, input revisions, analyst decisions, and links to any earlier run. |

Start with the versioned JSON that Streamlit exports and replay the case through the same deterministic Python model. The analyst can use the saved assumptions to inspect the matching case in Streamlit. [Investment API](P2_INVESTMENT_API.md)

## How to add a capability

Use the [Create advisory capability skill](../advisory/.agents/skills/create-advisory-capability/SKILL.md) for extensions.

1. Start with an example request and the output an analyst would accept.
2. Check the existing skills and tools for something reusable. Add a skill when the work needs reusable judgment or instructions, a Python tool when a step needs reliable execution, or a role when responsibility or review needs a distinct owner.
3. Add a short skill, role brief, or callable tool as appropriate. Document inputs, outputs, units, and how an analyst verifies the result. Put the domain reference behind the skill that needs it.
4. Check the file format and run a representative example. Ask whether the new capability improves a real case before adding it to the shared entry instructions.

A first extension could be a PPA comparison skill that standardizes the reference currency, delivery term, and which products are covered before comparing prices. It can use the existing valuation tool to test a change in contract coverage.

## First test and final walkthrough

Start with the public 100 MW California partial-PPA example. Reproduce the known valuation, connect the material assumptions to evidence, and report what could move the decision. Use the same input packet to compare manual analysis, a general-purpose LLM, and the advisory workflow. Track accuracy, citation support, analyst correction time, and run cost. Try a standalone market brief or memo review as a second example to check that the folder supports work outside the full investment sequence. [Phase 2 reference case](P2_SOLAR_CASE.md#run-in-streamlit)

The final deck and PDF should help an analyst orient themselves in the folder. Show the folder map, where to place an input, which skill and tool handle it, what a result packet looks like, and how a review finding or new capability changes the next run. Use `mbb-slides` as a reference for alignment and exhibit design. Build the exhibits around the actual file tree and case walkthrough.
