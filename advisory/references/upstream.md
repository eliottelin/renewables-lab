# Upstream design references

These revisions informed the local toolkit. The Phase 3 pilot uses its own instructions and the existing Python model. The referenced repositories provide ideas and optional integrations.

| Reference | What we use | When to bring in more |
|---|---|---|
| [Ponytail skill](https://github.com/DietrichGebert/ponytail/blob/ebd8654c2c627f721eb8f9c0d1bd4090a29f9e10/skills/ponytail/SKILL.md) · MIT | The simplest complete workflow and reuse of the model or tool already in the workspace. | Use the upstream coding skill for compatible development sessions when its full workflow helps. |
| [Paperclip](https://github.com/paperclipai/paperclip/blob/bba20403ba595e9112837c31b6fd908d35b3e885/README.md) · MIT | Explicit assignments, handoffs, and human approval. The pilot's lead and reviewer are portable role briefs. | Consider the app when several cases run concurrently or scheduled runs, budgets, and centralized approvals would save analyst time. The [Paperclip skill](https://github.com/paperclipai/paperclip/blob/bba20403ba595e9112837c31b6fd908d35b3e885/skills/paperclip/SKILL.md) expects Paperclip's task and API environment. |
| [Archify skill](https://github.com/tt-a1i/archify/blob/3dccf81688933b5a019b2487c806ccf2c54e840b/archify/SKILL.md) · Apache-2.0 in its skill metadata | Draw role ownership and data movement from the actual file and tool paths. | Try its renderer when the deck would benefit from an explorable architecture walkthrough or a reusable SVG. |
| [Humanizer skill](https://github.com/blader/humanizer/blob/a32f24407364c74c812b43c15926d638bee1e072/SKILL.md) · MIT | Remove repeated conclusions and filler. Keep the figures, evidence, and uncertainty the analyst needs. | Use the local [analyst-communication skill](../.agents/skills/analyst-communication/SKILL.md) for editing advisory outputs. |

To bring in an upstream skill, record the source path and commit, check its license and required tools, and try the specific skill on one public case. Keep local instructions short. When distributing a copied skill, include its upstream license and any notices required for its files.

## Codex, programmatic runs, and public data

Open the Renewables repository in Codex for the pilot. Keep one thread and one case directory per brief. Use a separate workspace when the work needs separate access, ownership, or publication. Share the toolkit and tools across those workspaces.

`AGENTS.md` provides shared workspace instructions. The role briefs can be read from a task prompt. A custom Codex subagent can later be defined as a TOML file under `.codex/agents/`. For automatic skill discovery in the advisory subdirectory, start Codex with that working directory. The skill is also linked explicitly from the workspace instructions. [Codex workspace instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Subagent configuration](https://learn.chatgpt.com/docs/agent-configuration/subagents)

The Phase 2 Python API is the local calculation interface. Use Codex interactively for the pilot, `codex exec` for repeatable command-line runs, or the Codex Python or TypeScript SDK if another application needs to start and manage those runs. [Valuation API](../../docs/P2_INVESTMENT_API.md) · [Codex CLI](https://learn.chatgpt.com/docs/non-interactive-mode) · [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk)

Use the existing CAISO and NOAA readers or public files from sources such as Berkeley Lab. Add a direct EIA API reader when a case needs its series. EIA API requests use a key, and EIA also offers bulk files. An MCP server can expose these same read-only operations as named tools to multiple agent clients. Preserve the source URL, delivery or publication time, and retrieval version whether the data arrives by API, file, or MCP. [CAISO historical data](https://www.caiso.com/notices/new-tool-now-available-on-caiso-oasis-website) · [EIA access](https://www.eia.gov/opendata/register.php) · [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)
