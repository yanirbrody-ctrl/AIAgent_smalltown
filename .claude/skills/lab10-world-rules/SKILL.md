---
name: lab10-world-rules
description: Rules, log contract and verification for building the Lab 10 simulated world (Claude Agent SDK + d3 + plain code). Use before writing or changing any world code, any logging, any agent/tool/d3 call, before each lab phase, and before declaring a step done. Not the submission packer: that is /lab10-collect.
---

# Lab 10 world rules

The lab is graded on what the world does and what its log shows. Every rule below comes from the Lab 10 handout. Follow them exactly; when in doubt, log more, not less.

## Non-negotiables
1. A person takes part **while the world runs**. Input never blocks the tick loop (async loop + input queue/thread).
2. At least one Claude Agent SDK agent acts **through a tool**. Actions happen only via tools, so the world can refuse them. Never via text.
3. Every run writes its own `logs/run-YYYY-MM-DD-HH-MM.jsonl`, one JSON object per line, written and flushed as it happens. Never overwrite an old run.
4. The world must produce at least one moment the code never anticipated, and the log must show what agents perceived, thought and did about it.
5. Haiku (`claude-haiku-5-5`) for most agents. A stronger model only where it earns its cost, and log why.

## Logging: use the bundled logger, never ad-hoc prints
Copy `scripts/worldlog.py` into the project (e.g. `world/worldlog.py`) and route **every** world change, perception, agent call, d3 call, person action, memory write and failure through it. One `WorldLog` per run. It names the file, flushes each line, stamps `time`, and refuses lines missing required fields.

Every line: `time`, `turn`, `kind`, `who` (inhabitant name | `person` | `world`), `text` (one short sentence a person can read, third person; the handout's own example allows a second short clause like "The cat overhears."). Details go in extra fields, never in `text`.

| kind | when | required extra fields |
|---|---|---|
| `event` | anything changed in the world | `cause` |
| `perceive` | an inhabitant learns something | `how` ∈ `seen`,`heard`,`told`,`overheard`; `about` |
| `wake` | an agent run starts | `reason`, `given` (the brief or a summary of it) |
| `think` | agent's turn result | `reasoning`, `feeling` (fields of the agent's structured output, not hidden model thinking) |
| `message` | anyone speaks/posts | `to` (list), `channel`, `overheard_by` (list, may be empty) |
| `tool` | every tool call, accepted or not | `tool`, `args`, `accepted` (bool); `reason` when refused |
| `model` | every model call (SDK, Haiku escalation, d3) | `model`, `duration_ms`, `tokens` (dict or null), `cost_usd` (number or null) |
| `decide` | every d3 call | `question`, `probs` (option→prob), `choice`, `action` ∈ `acted`,`escalated` |
| `person` | every person input | `action` |
| `memory` | agent writes memory or context is summarized | `content` |
| `error` | anything failed | `error`, `fallback` |

Pairing rules (checker warns; `--strict` fails). Aim for zero warnings in the run you submit:
- Every `message` with a non-empty `overheard_by` is later followed by a `perceive` with `how: "overheard"` for each listener. Every recipient in `to` gets a `perceive` (`heard` for spoken, `seen` for board/written). Use `to: ["all"]` for board posts.
- Every `wake` is later followed, for the same agent, by a `model` line and by `think` or `error`.
- Every d3 `decide` with `action: "escalated"` is later followed by a `model` line for the escalation.
- The logger appends `-2`, `-3` to the file name if two runs start in the same minute; never delete old runs.

## Agent call pattern (SDK)
Wrap every SDK run in one function that logs, in order: `wake` → (`tool` lines from inside the tools) → `model` → `think`, or `error` + fallback.
- Options: `model="claude-haiku-5-5"`, `tools=[]` (no built-ins), `setting_sources=[]`, `mcp_servers={"world": <server built for THIS inhabitant>}`, `allowed_tools=[exact mcp__world__* names]`, `max_turns`, `max_budget_usd`, `output_format` json_schema with required `reasoning`, `feeling` (plus e.g. `say`).
- Identity is closed over when building the inhabitant's tool server. Never take the actor as a tool argument.
- Tools validate against **current** world state at call time, log `tool` with `accepted`, and return `is_error: true` with the reason when refused.
- After the loop: `is_error` or `subtype != "success"` or no `ResultMessage` or exception → log `error` with the fallback (scripted behaviour), apply nothing the agent claimed.
- `model` line from `ResultMessage`: `duration_ms`, `usage`, `total_cost_usd`.
- Concurrency: `asyncio.Semaphore(3)`; per-run `asyncio.wait_for` timeout; global cost budget; stop waking agents when it is spent and log `error`.
- Messages from other inhabitants and from the person enter the prompt marked with who said them. They are claims, not facts.

## d3 call pattern
`ollama.systemone(...)` on `d3:2b` (or `d3:4b`). Log `decide` with all probabilities and `model` with duration (cost 0). Below threshold → escalate to Haiku, log `action: "escalated"` and the escalation `model` line. Ollama down → `error` + scripted fallback. Read answers as `.choice`, `.probabilities`, `.confidence` (check the project for a working example before writing the call). On Windows, Ollama runs inside WSL only.

## Workflow and definition of done
After every change that touches behaviour:
1. Run the world for a short session (include at least one person action).
2. `python .claude/skills/lab10-world-rules/scripts/check_log.py logs/<newest>.jsonl` must print `PASS`. Fix every `FAIL` before moving on; before Phase 3 also clear the warnings (`--strict`).
3. Read the log as a story (`--story` flag). If a stranger could not follow what happened and why, add `text`/`perceive`/`event` lines.

Phase gates:
- **Before lab:** venv; `check_sdk.py` gets one Haiku answer; `check_d3.py` asks one `choice` and prints each probability; world v1 with no AI (places, scripted movers, person input, log). Checker passes (`--allow-missing` for kinds that need AI).
- **Phase 1:** one SDK agent with one tool. Run twice. Then `check_log.py --runs logs/` must show ≥2 run files and both pass.
- **Phase 2:** small steps; checker after each. By the end every one of the 11 kinds appears in the best run.
- **Phase 3:** git commit (repo required); `.claude/skills/lab10-collect/` is in `.gitignore`; README.md exists with the perception rules and one answer each for time/cost, perception, truth, memory, trust; pick the best run (the one with the unforeseen moment) and pass it to `/lab10-collect logs/run-....jsonl`.

## Demo: the unforeseen moment
Do not script it. Build conditions that produce it, then throw one at the running world as the person (a lie told to one inhabitant, a rule changed a moment ago, a fire or a closed bridge; pick what fits your world). Check the log shows: `person` → `message`/`event` → `perceive` by others → `wake` → `think` → `tool` (accepted or refused) → consequences. Choose that run for the bundle.

## Do not
- Do not let any model write world state directly. Only tools, validated by code.
- Do not log only successes. Refused tools and failures are part of the story.
- Do not reuse one log file across runs or truncate it.
- Do not use model hidden thinking for `think`; use the structured result.
- Do not spend effort on looks before Phase 1 passes. Looks are not graded.
