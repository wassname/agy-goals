# agy-tasks

Plain-markdown goal and task tracking for Google Antigravity CLI (`agy`) using only the Python standard library.

Run `/agy-tasks:goals <idea>` to plan a session-scoped goal file (`.agents/goals/<last6>-v1.md`, keyed to your conversation ID so multiple panes in the same repo never collide and replans save as `-v2.md`), or drop a shared `goals.md` / `task.md` in your repository root. The plugin pins your goal statement, active tasks, and review callouts in a clickable bar below the prompt. Lifecycle hooks keep the agent aligned across sessions, and a tool hook blocks top-level goal tick-offs until a fresh read-only subagent verifies the diff and cited files.

<img width="1135" height="253" alt="image" src="https://github.com/user-attachments/assets/78c28a4e-fb10-487b-8950-96bbd8e37e85" />

## What it looks like

Given a `goals.md` at your repository root:

```markdown
# Goal
Find metastable steering states at layer 16 that stay coherent longer than baseline.

1. [x] Eval harness runs cleanly with no bugs found in spot-checks
  - [x] Fix prompt template
2. [/] Metastable states separate cleanly and make sense to a reader
  - [x] Load dataset & verify baseline
  - [/] Sweep layer 16 steering alpha
  - [ ] Compare against null baseline
3. [ ] Side-by-side demo shows longer coherence than baseline, logged in RESEARCH_JOURNAL.md
  - [ ] Generate side-by-side transcripts
  - [ ] Log numbers to journal

## Log
- 2026-12-31: Baseline verified in `outputs/baseline.json`.
- You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
- Needs you: include layer 20 too? (default: finish layer 16 first)
```

Antigravity CLI renders this below your default status bar, capped at five lines total:

```text
goals.md  ✓▸◻  1/3  │ Find metastable steering states at layer 16 that stay coherent longer th…
  ▸ 2. Metastable states separate cleanly and make sense to a reader  ✓▸◻ 1/3
    ▸ Sweep layer 16 steering alpha
  ? Needs you: include layer 20 too? (default: finish layer 16 first)
  i You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
```

The `goals.md` label is a clickable terminal hyperlink (OSC 8 `file://` URI) that opens the file in your editor. Completed goals and completed sub-tasks collapse automatically, shrinking to one summary line when everything finishes. Everything below `## Log` or `## Appendix` is ignored by the checklist parser, while `Needs you:` and `You should know:` lines appear in the bottom bar. When no goals file exists, the bar stays empty so it never duplicates Antigravity's built-in `update_steps` panel above the prompt.

## Install

Requires Python 3.10 or newer (standard library only).

1. Install the plugin from GitHub:

```bash
agy plugin install https://github.com/wassname/agy-tasks
```

2. Wire the status bar script into `~/.gemini/antigravity-cli/settings.json` so it stacks below the built-in model and quota line:

```bash
python3 ~/.gemini/config/plugins/agy-tasks/scripts/agy_tasks.py enable
```

3. Restart `agy` (for example `agy -c`) so the status bar, hooks, rule, skill, and verifier subagent load.

To remove later:

```bash
python3 ~/.gemini/config/plugins/agy-tasks/scripts/agy_tasks.py enable --disable
agy plugin uninstall agy-tasks
```

## How to use

Run `/agy-tasks:goals <idea>` inside an `agy` session to align on your goal (the skill inspects the repo read-only, drafts `# Goal`, numbered end-states, an optional `## Result mock-up`, and a `## Could look done without being done` check, grills you in 1–2 `ask_question` rounds, then writes `.agents/goals/<last6>-v1.md` using the last 6 chars of your `Conversation ID`), or create a shared `goals.md` / `task.md` by hand in your repository root. Once the file exists, the status bar and hooks activate automatically — and resuming with `agy -c` reattaches the same session goal.

Everything after setup works in plain English with the agent (no rigid subcommands to memorize):

- Say **"replan"** (writes `<last6>-v2.md` so `-v1.md` stays saved as history), **"pause goals"** (`<!-- paused -->`), **"resume goals"**, **"audit goals"**, or **"close this plan"** (adds `<!-- closed -->` to clear the bottom bar and silence hooks while preserving the saved plan file). Prefixing `/agy-tasks:goals` works too, or just ask normally.
- Edit `# Goal`, approved `## Result mock-up`, or level-1 checkboxes directly at any time. The agent sees your changes on the next turn and cannot rewrite user-owned sections (`PreToolUse` denies edits even under `always-proceed`; agent proposals go under `## Slop:` or a new `-v2.md` after approval).
- Mark agent-drafted sections with `## Slop:` (for example `## Slop: Notes`) so they stay editable by the agent and never outrank your goal; remove `Slop:` to approve a section.
- Use `Now: <step>` under `## Log` for open-ended exploration (rendered as `→ Now:` when no subtask is active), and `<!-- paused -->` to silence reminders and `Stop` nudges while keeping the bar visible as `(paused)`.
- When the agent tries to tick a level-1 goal `[x]`, the `PreToolUse` hook denies the edit until the read-only `task-verifier` subagent inspects `git diff` and cited files and replies `VERDICT: PASS`. Any `YOU SHOULD KNOW:` tradeoff flagged by `task-verifier` goes into `## Log` and surfaces in the bottom bar.
- For unattended loops, pair your goal file with Antigravity's built-in `/schedule` or `/goal` commands.

## File format

Lookup order (walking up from the current directory to the `.git` root):

1. **Session-scoped (default for `/agy-tasks:goals`):** `.agents/goals/<last6>-v<N>.md` matching the active `conversation_id`, picking the highest `vN`. If that latest version contains `<!-- closed -->`, the bar stays clear and hooks stay off without falling back to any root file.
2. **Repo-shared fallback:** `goals.md`, `goal.md`, `task.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`, or `.agents/task.md` (when no session file exists for the current conversation).

- The top `# Goal` first paragraph holds one short end-state sentence (~80 chars) shown in the bar; longer context/constraints belong in a second paragraph below it (read by the agent and verifier, hidden from the widget).
- First-level numbered checkboxes (`1. [ ]`, or `- [ ]`) hold observable user end-states (what "done" looks like, such as "eval harness passes spot-checks with no bugs found", rather than activities like "set up eval harness").
- Indented checkboxes (`  - [ ]`) hold concrete agent tasks to reach each outcome.
- Optional `## Result mock-up`, `## Could look done without being done`, `## Notes`, `## Log`, and `## Appendix` sections stay hidden from the 5-line widget while remaining visible to the agent and `task-verifier` (`Needs you:` and `You should know:` callouts surface in the bar).

Checkbox glyphs in the status bar: `[ ]` open (`◻`), `[/]` active (`▸`), `[x]` done (`✓`), `[!]` blocked (`!`), `[-]` skipped (`–`).

## Bundled components

| Component | Entry point | Scope |
| :--- | :--- | :--- |
| Runtime script | [scripts/agy_tasks.py](scripts/agy_tasks.py) | Status bar, hooks, setup |
| Lifecycle hooks | [hooks.json](hooks.json) | Session, turn, edit, stop |
| Goal verifier | [agents/task-verifier.md](agents/task-verifier.md) | Read-only subagent |
| Always-on rule | [rules/AGENTS.md](rules/AGENTS.md) | Active with `goals.md` / `task.md` |
| Slash skill | [skills/goals/SKILL.md](skills/goals/SKILL.md) | `/agy-tasks:goals` |

One Python script ([scripts/agy_tasks.py](scripts/agy_tasks.py)) powers the status widget, the hooks, and the `settings.json` helper. The status widget renders up to five monochrome lines below the prompt. The hooks inject open goals at `SessionStart`, check for manual edits or periodic drift at turn start (`PreInvocation`, preserving prompt cache), gate level-1 `[x]` ticks and goal rewrites in `PreToolUse`, and nudge once on `Stop` if a `[/]` item is still open.

## Local development

```bash
python3 -m unittest discover -s tests
agy plugin validate --strict .
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the live Herdr sibling-pane functional dev test recipe.

## Inspiration

Inspired by [wassname/pi-goals](https://github.com/wassname/pi-goals) (outcome-focused goals, user-owned goal wording, `Needs you` / `You should know` callouts, and fresh read-only verification) and [tintinweb/pi-tasks](https://github.com/tintinweb/pi-tasks) (compact persistent task widget), adapted as an 80/20 plugin for Antigravity CLI's `statusLine`, hooks, and subagents.

<!-- Drafted with Antigravity (Gemini) -->
