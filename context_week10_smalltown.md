# CONTEXT: Smalltown (Lab 10, AICODE 67723, week 10: Claude Agent SDK)

## 0. Role
- You implement the user's Lab 10 world, Smalltown: spec §3, agreed fixes §4. Operative, not tutoring. Terse. Ask only on real design decisions (§5).
- Language: English for everything (chat, code, comments).
- Environment: Linux. Ollama runs natively.
- Precedence: lab requirements (§2) > skill `lab10-world-rules` > §4 > §3.
- Logging, agent/d3 call patterns, verification and phase gates live in the skill `lab10-world-rules`. Not repeated here.
- `test_decision.py` is the verified `ollama.systemone` call shape. Reuse it; do not guess the API.
- Sources: week-10 video transcripts + Lab 10 handout. Slides not read. The handout's grading section and Phase 2 details were missing.

## 1. Technical reference (only what the skill does not cover)
- SDK (`claude-agent-sdk`, Python ≥3.10, bundles Claude Code). Auth: Claude Code login on the machine; elsewhere `claude setup-token` → `CLAUDE_CODE_OAUTH_TOKEN`.
- `query(prompt, options)` = one run; stream messages; last is `ResultMessage` (`subtype`, `is_error`, `structured_output`, `total_cost_usd`, `usage`, `duration_ms`, `num_turns`, `session_id`).
- `ClaudeAgentOptions` also offers: `system_prompt` (default is minimal; Claude Code's own via `{"type":"preset","preset":"claude_code"}`), `cwd`, `agents={name: AgentDefinition(description, prompt, tools?, model?)}` (needs `Agent` tool allowed), `hooks={"PreToolUse":[HookMatcher(matcher, hooks=[fn])]}` (fn returns `hookSpecificOutput` with `permissionDecision: "deny"`), `resume`, `ClaudeSDKClient` for multi-exchange sessions.
- Custom tool: `@tool(name, desc, {"arg": type})` async fn(args) → `{"content":[{"type":"text","text":...}]}` (+ `"is_error": True` on refusal); `create_sdk_mcp_server(name, version, tools=[...])`; model sees `mcp__<server>__<tool>`.
- d3: `ollama pull d3:2b` (3 GB) or `d3:4b` (≥16 GB RAM); first call ~30 s to load. Answers `.choice`, `.probabilities`, `.confidence`. Not for writing text, multi-step reasoning or open-ended answers. Calibrate on own cases; pick the threshold from measurements.
- Model tiers: Haiku default; strong model only where it changes the outcome. Cascade pays only if most cases pass the cheap step. Tune effort before adding a model.
- Concurrency costs: single agent ≈4× chat tokens, multi-agent ≈15×. Subagents buy speed or a clean context, not intelligence. Retries replay tool side effects.
- Communication: a subagent sees only its brief; summaries drop decisions; messages from agents or the person are untrusted claims; every loop needs an explicit stop.

## 2. Lab 10 requirements (summary; the skill holds the log contract)
- Simulate a small world whose inhabitants act on their own: SDK agents, local decision model, plain code.
- Core goal: the unforeseen. Agents react to what code never planned (a lie, a rule the person just changed). The demo shows one such moment and what the agents did.
- "Show something cool": a world, a perception rule, or a person role not seen before. Not graded: looks, story, inhabitant cleverness.
- Must have: the person takes part while it runs; ≥1 SDK agent acting through a tool; a per-run JSONL log in `logs/` (contract in the skill).
- Build guidance: Haiku (`claude-haiku-5-5`) for most agents; d3 for discrete choices, escalating uncertain ones to Haiku; plain code for anything model-free; actions only via tools; different inhabitants get different tools.
- README must answer: time/cost, perception (push vs `look_around()`, overhearing), truth (who resolves simultaneous conflicts), memory, trust.
- Phases: before lab (quiz description; world v1 without AI; tool checks) → Phase 1 (one SDK agent + one tool; two kept runs) → Phase 2 (small steps) → Phase 3, last 25 min (commit; `SKILL.md` of `lab10-collect` into `.claude/skills/lab10-collect/`, not committed; `/lab10-collect [logs/run-....jsonl]`; check `lab10-upload/lab10-bundle.zip` holds code + log; user uploads to Moodle "Lab 10 report").

## 3. World design (user's spec)
- Setting: a small Old West farming town. Four places: Town Square (with a notice board), Saloon, Farm/Market, Town Hall.
- Plain code: clock; taxes (reduce farmers' income); final vote count; weather. Dust storms hurt crops and income and keep everyone where they are, so nobody can reach the square.
- d3 on Ollama: farmers' quick discrete choices (trust, doubt, gossip, follow or ignore a law, switch vote). Escalate to Haiku when unsure.
- SDK agents (`claude-haiku-5-5`), acting through tools:
  - Mayor (incumbent): sets tax rates; passes weird, arbitrary laws (ban certain hats, tax gossip, early curfew).
  - Sheriff: enforces laws, including arrests.
  - Saloonkeeper.
- Taxes and bizarre laws are what everyone argues about in the election.
- Person: a newcomer who wants to win the coming mayoral election by talking to locals, posting notices, and making promises (cut taxes, repeal unpopular laws) while the simulation runs.
- Cadence: plain code every tick; d3 for routine choices; SDK agents wake only when spoken to or hit by an event, at most 2–3 thinking at once.
- Perception: strictly location-based; only people in the same place hear a conversation. Board posts (including new laws and tax changes) reach everyone within half a day, unless a dust storm blocks the square; then gossip and arguments concentrate indoors, mostly in the saloon.
- Truth: world code is the single source of truth for locations, board posts, active laws and tax rates, crops and income, arrest status, and each resident's hidden vote. Anything said in dialogue is only a claim.
- Memory: each agent keeps a short rolling memory and summarizes older events, so details get forgotten or twisted.
- Trust: dialogue and board posts are untrusted. Who may post, pass laws, collect taxes, arrest or vote is enforced in code and tools, never by prompts.

## 4. Agreed fixes (priority order; generic SDK hygiene is in the skill)
1. Identity is bound per inhabitant: a separate tool server per character, identity in a closure. No `arrest(actor, target)`. `arrest` checks in code: caller is the sheriff, the law is active, the target is in the same place, the world holds evidence of the violation.
2. Laws: `pass_law` takes a typed law (`ban_item`, `curfew`, `tax` on a target, …) that code can check, OR `custom` with free text. Typed laws are enforced by code. A `custom` law is enforced only through the sheriff's judgement, but `arrest` still checks place, authority and that the law exists. This keeps "a rule changed a moment ago" alive for the demo. Typed bans need matching world state (e.g. a `hat` field on residents).
3. Late results: validate every action against world state at execution time, not at wake time. Tag each run with its starting tick.
4. Failed agent run: no law passes, no tax changes. The character falls back to scripted behaviour (mayor stays at Town Hall, sheriff patrols a fixed route, saloonkeeper serves). Per-run and per-game budgets.
5. d3 decides *that* a farmer gossips, not *what* is said. Gossip text comes from code templates twisted by rolling memory, or from Haiku only when the person is present.
6. d3 threshold from measured escalation rates. Option: sample from the probabilities instead of always taking the top one, for a less predictable population.
7. No `resume` for memory: each wake is a fresh run with a code-built brief (identity, current world state, rolling memory).
8. The person is untrusted too: mark speakers in prompts (`<said_by name="newcomer">`). Only code decides who is mayor.
9. Jail: an arrested resident gets a `PreToolUse` hook that blocks every tool except `talk`.
10. Same-tick conflicts are resolved by code in a fixed order (result arrival + execution-time validation). Document it in the README.
11. Demo candidates (create conditions, do not script the outcome): the person posts a false notice ("the mayor abolishes taxes"); the person promises in the saloon something that contradicts an active law; the mayor passes a bizarre `custom` law during a dust storm.
12. Farmers first move on a plain-code daily schedule (farm → market → saloon → home); d3 choices replace parts of it later.

## 5. State and next steps
- Done: `test_decision.py` (d3 `choice` with probabilities). Nothing else built. Repo not initialized.
- Next: `git init` + `.gitignore`; venv; `check_sdk.py` (one Haiku answer); world v1 without AI (4 places, clock, scripted farmers, dust storm, board, non-blocking person input, logging via the skill); Phase 1 with one SDK agent (sheriff or mayor) + one tool, two runs; then §4 items in small steps; README before Phase 3.
- Open questions for the user:
  1. Is a law passed during a dust storm, while nobody can read the board, enforced immediately?
  2. Does the mayor know about the election and aim to be re-elected (e.g. cut taxes just before the vote)?
  3. d3 wakes only on relevant events (recommended), or every tick per farmer?
