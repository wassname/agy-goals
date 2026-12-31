---
name: goals
description: Plan (with a short ask_question grilling round), create, replan, audit, verify, or prune a root goals.md or task.md file rendered live in the Antigravity CLI status bar.
---

# Goals & Tasks (`goals.md` / `task.md`, `/agy-tasks:goals`)

Manage a plain-markdown `goals.md` (also recognizes `goal.md`, `task.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`) rendered live below the prompt and enforced by `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, and `Stop` hooks.

## Planning flow (default on `/agy-tasks:goals <idea>`)

Skip straight to writing if the user already gave concrete outcomes or asks to skip questions (e.g., "just make it" / "make dummy"). Otherwise:

1. **Read-only orient**: Briefly inspect relevant files so your draft and questions are grounded. Do not edit project files yet.
2. **Draft outcomes, not activities**: Propose a short `# Goal` paragraph in the user's words (only the first paragraph appears in the bottom widget; longer detail can sit below it) plus 1–4 level-1 **observable end-states** (what is true when done, not tasks to run). Add optional `## Result mock-up` (when output shape matters, like tables/plots/demos) and `## Could look done without being done` (the subtle failure or proxy hack to reject) below the checklist.
3. **Grill with `ask_question` (1 round, at most 3–4 questions)**: Ask only consequential questions that change the **outcome, judging bar, scope, or spend/compute** — each with a `(Recommended)` default. Settle routine implementation choices yourself; never ask how to loop or when to stop.
4. **Write & start**: Write `goals.md` keeping the user's wording verbatim, mark the active item `[/]`, and start working.

## Format

```markdown
# Goal
Find metastable steering states at layer 16 that stay coherent longer than baseline.

Additional context or constraints can live in a second paragraph here (read by the agent and verifier, hidden from the 5-line widget).

- [x] Eval harness runs cleanly with no bugs found in spot-checks
  - [x] Fix prompt template
  - [x] Verify null baseline
- [/] Metastable states separate cleanly and make sense to a reader
  - [x] Load dataset & verify baseline
  - [/] Sweep layer 16 steering alpha
  - [ ] Compare against null baseline
- [ ] Side-by-side demo shows longer coherence than baseline, logged with raw outputs
  - [ ] Generate side-by-side transcripts
  - [ ] Log numbers to RESEARCH_JOURNAL.md

## Result mock-up
(Optional: sketch of the finished table, plot, or output; hidden from the status bar.)

## Could look done without being done
- High coherence score caused by repetitive text instead of genuine steering.

## Log
- 2026-12-31: Baseline verified in `outputs/baseline.json` (coherence 0.41).
- You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
- Needs you: include layer 20 too? (default: finish layer 16 first)
```

Checkboxes: `[ ]` open · `[/]` active · `[x]` verified done · `[!]` blocked · `[-]` skipped.

Everything under `## Result mock-up`, `## Could look done without being done`, `## Notes`, `## Log`, or `## Appendix` is hidden from the 5-line status bar while remaining visible to the agent and `task-verifier`.

## Other actions

- **Replan (`/agy-tasks:goals replan`)**: Run one quick `ask_question` round if the new direction is ambiguous, propose updated `# Goal` / level-1 wording (user confirms via the `PreToolUse` prompt), and move superseded goals into `## Appendix`.
- **Verify a level-1 goal**: Before ticking a level-1 goal `[x]`, invoke the read-only `task-verifier` subagent to check `git diff` and cited files against `# Goal`, `## Result mock-up`, and `## Could look done without being done`. `PreToolUse` denies level-1 `[x]` edits until `task-verifier` returns `VERDICT: PASS`. Record evidence under `## Log`, and copy any `YOU SHOULD KNOW:` line verbatim.
- **Audit / Sync**: Compare open goals and sub-tasks against actual files and logs without silently rewriting user-owned goals.
- **Prune**: Only when asked, move old `[x]` / `[-]` goals into `## Appendix`.
