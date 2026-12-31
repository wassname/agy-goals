# Goal & Task Tracking (`task.md`)

When a root `task.md` (or `tasks.md` / `TASKS.md` / `.agents/tasks.md`) exists in the workspace — or when the user asks to track work in a task file — keep it accurate as you work using normal file edits. Default to root `task.md` for new files so the user can spot and edit it easily.

Structure (rendered live in the CLI status widget):
- Top paragraph (under `# Goal` or opening text): short user goal statement
- First-level list (`- [ ]`): user goals / milestones
- Indented sub-items (`  - [ ]`): tasks under that goal
- Optional `## Log` or `## Appendix` at the bottom: dated notes, evidence links, decisions, and reasons for skipped/blocked items (ignored by the status widget parser)

Checkbox legend:
- `[ ]` open · `[/]` in progress (1–2 active) · `[x]` done (after verifying) · `[!]` blocked / needs user · `[-]` skipped

Rules:
- Treat the goal statement and top-level user goals as user-owned: propose changes rather than silently rewriting them; freely add/update indented sub-tasks, checkboxes, and `## Log` entries as you work.
- Before marking a first-level user goal `[x]`, invoke the `task-verifier` subagent (read-only) to verify workspace evidence against the goal statement, and record the evidence path in `## Log`.
- Never silently delete unchecked items — mark `[-]` with a brief reason in `## Log` or ask the user.
- Do not create a `task.md` unprompted for quick 1–2 step requests.
