# Goal & Task Tracking (`goals.md` / `task.md`)

When a root `goals.md` or `task.md` (also `goal.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`) exists in the workspace — or when the user asks to track multi-step work — keep it accurate with normal file edits. Default to root `goals.md` for new files.

Structure (rendered live in the CLI status bar):
- `# Goal` paragraph: user's actual end-state in plain words (what success looks like and how they will judge it).
- Level-1 checkboxes (`- [ ]`): observable user outcomes / end-states — what is true when done, not activities (e.g., "eval harness passes spot-checks with no remaining bugs", not "set up eval harness").
- Indented checkboxes (`  - [ ]`): concrete tasks / actions to reach that outcome.
- Optional `## Log` / `## Appendix` at the bottom: dated 1-line evidence links and decisions (ignored by checklist parser).
- Optional callouts surfaced in the status bar: `Needs you: <question> (default: <what you act on>)` (written by you when a decision is the user's), and `You should know: <real tradeoff or risk>` (copied verbatim when `task-verifier` flags one; never routine status notes).

Checkboxes: `[ ]` open · `[/]` active (1–2) · `[x]` verified done · `[!]` blocked · `[-]` skipped.

Rules (enforced by `PreToolUse`):
- The user's `# Goal` and level-1 wording outrank agent summaries; editing them prompts the user. Freely update indented sub-tasks, checkboxes, `## Log`, and `Needs you:` lines.
- Marking a level-1 goal `[x]` is blocked until the read-only `task-verifier` subagent inspects `git diff` and cited files and returns `VERDICT: PASS`. If `task-verifier` includes a `YOU SHOULD KNOW:` line, copy it verbatim into `## Log` as `You should know: ...`.
- Keep moving instead of stalling on routine choices: record `Needs you: ... (default: ...)` and act on your default. Never silently delete unchecked items.
- Do not create a `goals.md` unprompted for quick 1–2 step requests.
