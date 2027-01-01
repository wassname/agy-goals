---
name: goals
description: Plan (with ask_question grilling, GOAL + RESULT MOCK-UP), create, replan (-v2), pause/resume, close, audit, or verify a session-scoped .agents/goals/<last6>-v1.md (or root goals.md) rendered live in the Antigravity CLI status bar.
---

# Goals & Tasks (`.agents/goals/<last6>-v1.md`, `/agy-goals:goals`)

Manage a plain-markdown session goal file at `.agents/goals/<last6>-v1.md` (where `<last6>` is the last 6 hex characters of your `Conversation ID` in `<user_information>`, e.g. `.agents/goals/4664ac-v1.md`) rendered live below the prompt and enforced by `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, and `Stop` hooks. Manual repo-root `goals.md` / `task.md` files also work as a fallback when no session file exists.

## Planning flow (`/agy-goals:goals <idea>`)

Skip straight to writing if the user already gave concrete outcomes or asks to skip questions (for example "just make it" or "make dummy"). Otherwise:

1. **Read-only orient**: Inspect relevant repo files first so your draft and questions are grounded. Do not edit project files yet.
2. **Propose outcomes, not activities**: Present a short draft in chat:
   - `GOAL`: one short plain sentence (**<= 75 chars**) in the user's words as the first paragraph under `# Goal` so it fits unclipped in the 1-line status-bar header; put longer constraints, judging details, or budget limits in a second paragraph below it.
   - `LEVEL-1 END-STATES`: 1–4 short (**<= 75 chars**) numbered observable outcomes (what is true when done, not tasks to run; keep sub-tasks to 1 short phrase ~60–90 chars and `## Log` to 1-line dated pointers so the whole file stays under ~60 lines / ~5 KB).
   - `RESULT MOCK-UP` (when output shape matters): 10–20 lines with placeholders showing how working, not working, and unclear results read. Every line and column must earn its ink (Tufte): a table is often best for comparing runs, paired with the direct answer to the question and how we know (why the table means what it says). Whenever using a table, follow `markdown-tables`: key in column 1, one clear primary metric in column 2 (one comparable number per cell, direction arrow glued to header, bold best), rows ranked best-first, and a short caption below explaining what the metric measures and how we know.
   - `COULD LOOK DONE WITHOUT BEING DONE`: the subtle failure or proxy hack to reject.
3. **Grill with `ask_question` (1–2 rounds, at most 4 questions)**: Ask only consequential questions that change the **outcome, judging bar, scope, or spend/compute**, each with a `(Recommended)` default. If relevant user skills clearly fit, include a multi-select question for which skills to apply at which stage. Settle routine implementation choices yourself; never ask how to loop or when to stop.
4. **Direct edits win**: If the user quotes wording or edits the goal file directly, keep their exact text verbatim and build on it.
5. **Write & start**: Take the last 6 characters of your `Conversation ID` (from `<user_information>`), pick the next version (`v1`, or `v2`/`v3` if earlier versions already exist in `.agents/goals/`), save `.agents/goals/<last6>-v<N>.md`, mark agent-drafted optional sections with `## Slop:` (for example `## Slop: Notes`), mark the active item `[/]` (or write a `Now:` line for open-ended exploration), and start working.

## Format

```markdown
# Goal
Find metastable steering states at layer 16 that stay coherent longer than baseline.

Extra context or constraints can live in a second paragraph here (read by the agent and verifier, hidden from the 5-line widget).

1. [x] Eval harness runs cleanly with no bugs found in spot-checks
  - [x] Fix prompt template
2. [/] Metastable states separate cleanly and make sense to a reader
  - [x] Load dataset & verify baseline
  - [/] Sweep layer 16 steering alpha
  - [ ] Compare against null baseline
3. [ ] Side-by-side demo shows longer coherence than baseline, logged with raw outputs

## Result mock-up
(Optional: sketch of the finished result — every line and column earns its ink (Tufte); a table works best paired with the answer, how we know, one clear primary metric, and a caption per `markdown-tables`. Approved by user, hidden from widget.)

## Could look done without being done
- High coherence score caused by repetitive text instead of genuine steering.

## Slop: Notes
- skills: ml-debug (audit runs), tufte-viz (final figure)

## Log
- 2026-12-31: Baseline verified in `outputs/baseline.json` (coherence 0.41).
- Now: sweeping layer 16 alpha grid (0.5..2.0)
- You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
- Needs you: include layer 20 too? (default: finish layer 16 first)
```

Checkboxes: `[ ]` open · `[/]` active · `[x]` verified done · `[!]` blocked · `[-]` skipped.

`## Slop:` sections hold unapproved agent drafts and never outrank `# Goal`, `## Result mock-up`, or user messages; removing `Slop:` approves a section (and locks it under `PreToolUse`). Everything under `## Result mock-up`, `## Could look done without being done`, `## Slop:*`, `## Log`, or `## Appendix` stays hidden from the 5-line widget, while `Now:`, `Needs you:`, and `You should know:` surface cleanly in the bar. Keep `## Log` strictly to 1-line dated pointers (put multi-line results in `RESEARCH_JOURNAL.md` or `slop/`), keep `Now:` to ~80 chars replaced in place, only write `You should know:` when emitted by `task-verifier` (enforced by `PreToolUse`), and clear resolved `You should know:` / `Needs you:` lines so they don't go stale.

## Other actions (plain English or `/agy-goals:goals ...`)

These are plain-English requests to the agent, not rigid CLI flags — the user can simply say "replan", "pause the goal", "close this plan", or prefix `/agy-goals:goals ...`:

- **Replan** (*"replan"* / `/agy-goals:goals replan`): Run one quick `ask_question` round if needed, then write the updated plan to the next version `.agents/goals/<last6>-v<N+1>.md` (the plugin automatically switches to the highest `vN` while keeping `-v1.md` saved as history). For a manual root `goals.md`, draft proposals under `## Slop: Proposed replan` for the user to apply directly.
- **Pause / Resume** (*"pause goals"* / *"resume goals"*): Add or remove `<!-- paused -->` at the top of the goal file. While paused, `Stop` nudges and periodic reminders turn off, and the status bar shows `(paused)`.
- **Close** (*"close this plan"* / *"done with this goal"*): Add `<!-- closed -->` at the top of the goal file so the bottom status bar clears and hooks turn off while keeping the saved plan file on disk (starting a new goal later creates `-v<N+1>.md`).
- **Verify a level-1 goal**: Before ticking a level-1 goal `[x]`, invoke the read-only `task-verifier` subagent to check `git diff` and cited files against `# Goal`, `## Result mock-up`, and `## Could look done without being done`. `PreToolUse` denies level-1 `[x]` edits until `task-verifier` returns `VERDICT: PASS`. Record evidence under `## Log`, and copy any `YOU SHOULD KNOW:` line verbatim.
- **Audit / Sync** (*"audit goals"*): Compare open goals and sub-tasks against actual files and logs without silently rewriting user-owned sections.
