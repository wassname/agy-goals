# Goal & Task Tracking (`goals.md` / `task.md`)

When a root `goals.md` or `task.md` (also `goal.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`) exists in the workspace — or when the user asks to track multi-step goals in a file — keep it accurate as you work using normal file edits. Default to root `goals.md` for new files so the user can spot and edit it easily.

Structure (rendered live in the CLI status widget):
- Top paragraph (under `# Goal` or opening text): short user goal statement
- First-level list (`- [ ]`): user goals / milestones
- Indented sub-items (`  - [ ]`): tasks under that goal
- Optional `## Log` or `## Appendix` at the bottom: dated notes, evidence links, decisions, and reasons for skipped/blocked items (ignored by the status widget parser)
- Optional callout lines anywhere (surfaced in the status bar): `Needs you: <question>` and `You should know: <tradeoff or surprise>`

Checkbox legend:
- `[ ]` open · `[/]` in progress (1–2 active) · `[x]` done (after verifying) · `[!]` blocked / needs user · `[-]` skipped

Rules (enforced by the `PreToolUse` hook):
- The `# Goal` statement and level-1 user goal wording are user-owned; editing them prompts the user for approval. Freely add/update indented sub-tasks, checkboxes, `## Log` entries, and `You should know:` / `Needs you:` callouts.
- Marking a level-1 user goal `[x]` is blocked by `PreToolUse` until you invoke the read-only `task-verifier` subagent to inspect `git diff` and cited files and it replies with `VERDICT: PASS` plus cited checks. Record the evidence path in `## Log`.
- Never silently delete unchecked items — mark `[-]` with a brief reason in `## Log` or ask the user.
- Do not create a `goals.md` or `task.md` unprompted for quick 1–2 step requests.
