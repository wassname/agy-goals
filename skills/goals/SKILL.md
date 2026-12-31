---
name: goals
description: Create, audit, update, verify, or prune a root goals.md or task.md file (goal statement + level-1 user goals -> indented tasks + Log/Appendix + callouts) rendered live in the Antigravity CLI status bar.
---

# Goals & Tasks (`goals.md` / `task.md`, `/agy-tasks:goals`)

Manage a plain-markdown `goals.md` (also recognizes `goal.md`, `task.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`) rendered live below the prompt and enforced by `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, and `Stop` hooks.

## Format

Write level-1 items as **observable end-states** (what "done" looks like and how the user judges it), not activities. Put the concrete actions to get there as indented sub-tasks:

```markdown
# Goal
Find metastable steering states at layer 16 that stay coherent longer than baseline (not just higher norm or repetitive output).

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

## Log
- 2026-12-31: Baseline verified in `outputs/baseline.json` (coherence 0.41).
- You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
- Needs you: include layer 20 too? (default: finish layer 16 first)
```

Checkboxes: `[ ]` open · `[/]` active · `[x]` verified done · `[!]` blocked · `[-]` skipped.

Everything under `## Log` or `## Appendix` is ignored by the checklist parser; `Needs you:` (user decisions with your default) and `You should know:` (real tradeoffs flagged by `task-verifier`) appear directly in the bottom status bar.

## Actions

- **Create**: Default to root `goals.md`. Write `# Goal` and level-1 items as observable end-states in the user's words (include what could look done without being done when useful), concrete actions as indented sub-tasks, and an empty `## Log`.
- **Verify a level-1 goal**: Before ticking a level-1 goal `[x]`, invoke the read-only `task-verifier` subagent to check `git diff` and cited files. `PreToolUse` denies level-1 `[x]` edits until `task-verifier` returns `VERDICT: PASS`. Record the evidence path under `## Log`, and copy any `YOU SHOULD KNOW:` line from `task-verifier` verbatim.
- **Audit / Sync**: Compare open goals and sub-tasks against actual files and logs without rewriting user-owned goals.
- **Prune**: Only when asked, move old `[x]` / `[-]` goals into `## Appendix` (completed goals collapse automatically in the bar).
