---
name: tasklist
description: Create, audit, update, verify, or prune a root task.md file (goal statement + level-1 user goals -> level-2 tasks + Log/Appendix) that renders live in the Antigravity CLI statusLine widget.
---

# Goals & Tasks (`task.md`, `/tasklist`)

Manage a plain-markdown root `task.md` (also recognizes `tasks.md`, `TASKS.md`, `.agents/tasks.md`, `.agy/tasks.md`) rendered live below the prompt by the `agy-tasks` statusLine widget and watched by its `SessionStart`, `PreInvocation`, and `Stop` hooks.

## Format

Put a 1–2 sentence goal statement at the top, user goals as first-level checkboxes, tasks as indented sub-items, and an optional `## Log` or `## Appendix` section at the bottom for dated evidence and notes:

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
```

Checkbox legend: `[ ]` open · `[/]` active · `[x]` verified done · `[!]` blocked / needs user · `[-]` skipped.

Everything under `## Log` or `## Appendix` (also `## Notes`, `## Evidence`) is ignored by the status widget parser so dated notes and evidence never clutter the bottom bar.

## Actions

- **Create**: Default to root `task.md`. Draft the short `# Goal` statement, first-level user goals, initial indented sub-tasks (marking the active one `[/]`), and an empty `## Log` section.
- **Verify a level-1 goal**: Before ticking a first-level user goal `[x]`, delegate a read-only check to the `task-verifier` subagent with the goal text and cited evidence paths. Mark `[x]` only on `PASS` and append a dated evidence line under `## Log`.
- **Audit / Sync**: Compare open goals and sub-tasks against actual repo state and logs, updating checkboxes truthfully without silently rewriting user goals.
- **Prune**: Only when asked, move old `[x]` / `[-]` goals into `## Appendix` (the widget collapses completed goals and sub-tasks automatically).
