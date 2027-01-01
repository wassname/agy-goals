# Goal & Task Tracking (`.agents/goals/<last6>-v1.md` / `goals.md`)

When a session goal file (`.agents/goals/<last6>-v<N>.md`, using the last 6 chars of your `Conversation ID`) or a manual repo-root `goals.md` / `task.md` exists — or when the user asks to track multi-step work — keep it accurate with normal file edits. Default to session-scoped `.agents/goals/<last6>-v1.md` for new plans so sibling panes in the same repo never collide and plans stay saved as `-v1`, `-v2`, ...

Structure (rendered live in the CLI status bar — keep the whole file lean, under ~60 lines / ~5 KB):
- `# Goal` first paragraph: one short plain sentence (**<= 75 chars**) stating the user's end-state so it fits unclipped in the status-bar header; put longer constraints or budget caps in a second paragraph below it.
- Level-1 numbered checkboxes (`1. [ ]`, `2. [ ]`): short (**<= 75 chars**) observable user outcomes / end-states — what is true when done, not activities (e.g., "eval harness passes spot-checks with no remaining bugs", not "set up eval harness").
- Indented checkboxes (`  - [ ]`): 1 short phrase (~60–90 chars) per concrete task; never dump run numbers or multi-sentence summaries into checkbox lines.
- Optional hidden sections read by agent and verifier: `## Result mock-up` (user-approved; every line/column earns its ink per Tufte — pair tables with the direct answer, how we know, one clear primary metric, and a caption per `markdown-tables`), `## Could look done without being done`, `## Slop: Notes` (agent drafts; never outrank `# Goal` or user messages), and `## Log` / `## Appendix` (**strictly 1-line dated pointers** to reports/journals, never multi-paragraph lab reports).
- Optional callouts surfaced in the status bar (put under `## Log`): `Now: <current step>` (1 short phrase ~80 chars, replaced in place), `Needs you: <question> (default: <what you act on>)` (clear once answered), and `You should know: <real tradeoff or risk>` (**strictly `task-verifier`-only**, enforced by `PreToolUse`; clear or demote to a dated log line once resolved).
- Toggles: `<!-- paused -->` silences `Stop` nudges and periodic reminders while keeping `(paused)` visible; `<!-- closed -->` clears the status bar and hooks while preserving the saved plan file.

Checkboxes: `[ ]` open · `[/]` active (1–2) · `[x]` verified done · `[!]` blocked · `[-]` skipped.

Rules (enforced by `PreToolUse`):
- `# Goal`, approved `## Result mock-up` (without `Slop:`), and level-1 wording are user-owned and locked by `PreToolUse` (put proposed revisions under `## Slop:`, write `<last6>-v(N+1).md` after user approval on replan, or ask the user to edit directly). Freely update indented sub-tasks, checkboxes, `## Slop:` sections, `## Log`, `Now:`, and `Needs you:` lines.
- Marking a level-1 goal `[x]` is blocked until the read-only `task-verifier` subagent inspects `git diff` and cited files and returns `VERDICT: PASS`. `You should know:` is also gated by `PreToolUse` to caveats actually emitted by `task-verifier` (`YOU SHOULD KNOW:`) or carried forward from an earlier `-v<N>.md`.
- Keep moving instead of stalling on routine choices: record `Needs you: ... (default: ...)` and act on your default. Never silently delete unchecked items.
- Do not create a goal file unprompted for quick 1–2 step requests.
