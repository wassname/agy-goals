# Goal & Task Tracking (`goals.md` / `task.md`)

When a root `goals.md` or `task.md` (also `goal.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`) exists in the workspace — or when the user asks to track multi-step work — keep it accurate with normal file edits. Default to root `goals.md` for new files.

Structure (rendered live in the CLI status bar):
- `# Goal` first paragraph: one short plain sentence (~80 chars) stating the user's end-state so it fits on one status-bar line; put longer constraints or context in a second paragraph below it.
- Level-1 numbered checkboxes (`1. [ ]`, `2. [ ]`): observable user outcomes / end-states — what is true when done, not activities (e.g., "eval harness passes spot-checks with no remaining bugs", not "set up eval harness").
- Indented checkboxes (`  - [ ]`): concrete tasks / actions to reach that outcome.
- Optional hidden sections read by agent and verifier: `## Result mock-up` (user-approved), `## Could look done without being done`, `## Slop: Notes` (agent drafts; never outrank `# Goal` or user messages), and `## Log` / `## Appendix` (dated 1-line evidence links).
- Optional callouts surfaced in the status bar: `Now: <current step>` (shown when no subtask is active), `Needs you: <question> (default: <what you act on>)`, and `You should know: <real tradeoff or risk>` (copied verbatim when `task-verifier` flags one; never routine status notes).
- Pause toggle: `<!-- paused -->` at the top disables `Stop` nudges and periodic reminders.

Checkboxes: `[ ]` open · `[/]` active (1–2) · `[x]` verified done · `[!]` blocked · `[-]` skipped.

Rules (enforced by `PreToolUse`):
- `# Goal`, approved `## Result mock-up` (without `Slop:`), and level-1 wording are user-owned and locked by `PreToolUse` (put proposed revisions under `## Slop:` or ask the user to edit `goals.md`). Freely update indented sub-tasks, checkboxes, `## Slop:` sections, `## Log`, `Now:`, and `Needs you:` lines.
- Marking a level-1 goal `[x]` is blocked until the read-only `task-verifier` subagent inspects `git diff` and cited files and returns `VERDICT: PASS`. If `task-verifier` includes a `YOU SHOULD KNOW:` line, copy it verbatim into `## Log` as `You should know: ...`.
- Keep moving instead of stalling on routine choices: record `Needs you: ... (default: ...)` and act on your default. Never silently delete unchecked items.
- Do not create a `goals.md` unprompted for quick 1–2 step requests.
