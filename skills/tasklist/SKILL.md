---
name: tasklist
description: Create, audit, update, verify, or prune a root goals.md or task.md file (goal statement + level-1 user goals -> level-2 tasks + Log/Appendix + You should know callouts) that renders live in the Antigravity CLI statusLine widget.
---

# Goals & Tasks (`goals.md` / `task.md`, `/tasklist`)

Manage a plain-markdown root `goals.md` or `task.md` (also recognizes `goal.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`) rendered live below the prompt by the `agy-tasks` statusLine widget and enforced by its `SessionStart`, `PreInvocation`, `PreToolUse`, and `Stop` hooks.

## Format

Put a 1–2 sentence goal statement at the top, user goals as first-level checkboxes, tasks as indented sub-items, and an optional `## Log` or `## Appendix` section at the bottom for dated evidence, `You should know:`, and `Needs you:` callouts:

```markdown
# Goal
Find metastable steering states at layer 16 and verify they stay coherent longer than baseline.

- [/] Map metastable directions across layers 12-20
  - [x] Load dataset & verify baseline
  - [/] Sweep layer 16 steering alpha
  - [ ] Compare against null baseline
- [ ] Write demo & log result to RESEARCH_JOURNAL.md
  - [ ] Generate side-by-side transcripts
  - [ ] Log numbers to journal

## Log
- 2026-12-31: Baseline verified in `outputs/baseline.json` (coherence 0.41).
- You should know: layer 16 sweep takes ~8 min per alpha on one GPU.
- Needs you: include layer 20 too, or stop at layer 16?
```

Checkbox legend: `[ ]` open · `[/]` active · `[x]` verified done · `[!]` blocked / needs user · `[-]` skipped.

Everything under `## Log` or `## Appendix` is ignored by the checklist parser, while `Needs you:` and `You should know:` lines are surfaced directly in the bottom status bar.

## Actions

- **Create**: Default to root `goals.md` (or `task.md` if the user prefers). Draft the short `# Goal` statement, first-level user goals, initial indented sub-tasks (marking the active one `[/]`), and an empty `## Log` section.
- **Verify a level-1 goal**: Before ticking a first-level user goal `[x]`, invoke the read-only `task-verifier` subagent to check `git diff` and cited evidence files. The `PreToolUse` hook denies `[x]` edits to level-1 goals until `task-verifier` returns `VERDICT: PASS` with cited checks. Append the evidence line under `## Log`.
- **Audit / Sync**: Compare open goals and sub-tasks against actual repo state and logs, updating checkboxes truthfully without rewriting user-owned goals.
- **Prune**: Only when asked, move old `[x]` / `[-]` goals into `## Appendix` (the widget collapses completed goals and sub-tasks automatically).
