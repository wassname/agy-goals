# agy-goals

Plain-markdown goal and task tracking for Google Antigravity CLI (`agy`), using only the Python standard library.

Long agent sessions often drift away from what you asked for. This plugin reads a plain Markdown file (a goal file) and displays your goal statement, open tasks, and review notices in a compact bar below the prompt (a status line widget). Automatic checks (lifecycle hooks) protect your goal wording from silent edits and block top-level tick-offs until a fresh read-only subagent (the goal verifier) checks your files on disk.

<img width="2205" height="192" alt="image" src="https://github.com/user-attachments/assets/6f61a30d-737b-4ecf-9b8c-f73d139aca32" />


## What it looks like

A goal file holds a short goal statement, numbered top-level outcomes, indented tasks, and an optional log section. Given a `goals.md` file in your repository:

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

Antigravity CLI renders this below the built-in model and quota line, capped at five lines:

```text
goals.md  ✓▸◻  1/3  │ Find metastable steering states at layer 16 that stay coherent longer th…
  ▸ 2. Metastable states separate cleanly and make sense to a reader  ✓▸◻ 1/3
    ▸ Sweep layer 16 steering alpha
  ? Needs you: include layer 20 too? (default: finish layer 16 first)
  i You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
```

Clicking the filename in the bar opens the goal file in your editor through a terminal hyperlink (OSC 8 `file://` URI). Finished outcomes and finished sub-tasks collapse automatically, leaving one summary line when every outcome is done. Everything under `## Log` or `## Appendix` stays out of the checklist, while `Needs you:` and `You should know:` lines still appear in the bar. When no goal file is active, the bar stays empty so it does not duplicate Antigravity's built-in steps panel.

## Install

This plugin requires Python 3.10 or newer with no external packages.

1. Install the plugin from GitHub:

```bash
agy plugin install https://github.com/wassname/agy-goals
```

2. Add the status bar command to `~/.gemini/antigravity-cli/settings.json` so it stacks below the built-in status line:

```bash
python3 ~/.gemini/config/plugins/agy-goals/scripts/agy_goals.py enable
```

3. Restart `agy` (for example `agy -c`) so the status bar, hooks, rule, skill, and goal verifier load.

To remove the plugin later:

```bash
python3 ~/.gemini/config/plugins/agy-goals/scripts/agy_goals.py enable --disable
agy plugin uninstall agy-goals
```

## How to use

Run `/agy-goals:goals <idea>` inside an `agy` session to start a plan. The skill inspects the repository without editing files, drafts your goal and outcomes, asks one or two rounds of clarifying questions through `ask_question`, and saves a session-scoped goal file at `.agents/goals/<last6>-v1.md` using the last six characters of your conversation ID. Resuming the session with `agy -c` reattaches the same file, and sibling panes in the same repository stay isolated from each other.

After setup, you can manage the plan in plain English:

- Ask the agent to replan to save an updated version at `<last6>-v2.md` while keeping earlier versions on disk.
- Ask the agent to pause or resume to add or remove `<!-- paused -->`, which turns off reminders and stop nudges while showing `(paused)` in the bar.
- Ask the agent to close the plan to add `<!-- closed -->`, which clears the status bar and turns off hooks while preserving the saved file.
- Ask the agent to audit the goal file to compare open items against actual files and logs.

You can also edit `# Goal`, approved `## Result mock-up`, or top-level checkboxes directly in your editor. The agent reads your changes on the next turn. A `PreToolUse` hook denies agent edits to those user-owned sections even when `toolPermission` is set to `always-proceed`.

Sections prefixed with `## Slop:` (for example `## Slop: Notes`) hold unapproved agent drafts. Agents can edit `## Slop:` sections freely, and removing the `Slop:` prefix approves a section and locks it under `PreToolUse`.

When an agent tries to mark a top-level outcome `[x]`, `PreToolUse` denies the edit until the read-only `task-verifier` subagent inspects `git diff` and cited files and returns `VERDICT: PASS`. `You should know:` callouts are also gated by `PreToolUse` to caveats actually emitted by `task-verifier` (or carried forward from an earlier plan version), so routine agent notes stay in `Now:` or `## Log`.

For unattended loops, pair a goal file with Antigravity's built-in `/schedule` or `/goal` commands.

## File format

When looking for a goal file, the plugin checks your current directory and walks up to the `.git` root (non-git folders stay scoped to the current directory):

1. Session goal files in `.agents/goals/<last6>-v<N>.md` matching the active conversation ID, selecting the highest version number. If the latest version contains `<!-- closed -->`, the bar stays empty and hooks stay off.
2. Shared repository files (`goals.md`, `goal.md`, `task.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`, or `.agents/task.md`) as a fallback when no session file exists.

Keep the first paragraph under `# Goal` to one short sentence (about 80 characters) so it fits cleanly on the header line; longer constraints belong in a second paragraph below it. Top-level numbered checkboxes (`1. [ ]`, or `- [ ]`) state observable end-states (what is true when the work finishes). Indented checkboxes (`  - [ ]`) hold concrete tasks to reach each outcome.

Optional sections (`## Result mock-up`, `## Could look done without being done`, `## Slop:*`, `## Log`, and `## Appendix`) stay hidden from the five-line widget while remaining visible to the agent and `task-verifier`. Inside `## Log`, `Now: <step>` displays live as `→ Now:` in the status bar alongside `Needs you:` and verifier-only `You should know:` callouts. Keep `## Log` to dated one-line pointers so the file stays compact.

Checkbox glyphs in the status bar: `[ ]` open (`◻`), `[/]` active (`▸`), `[x]` done (`✓`), `[!]` blocked (`!`), `[-]` skipped (`–`).

## Bundled components

| Component | Entry point | Scope |
| :--- | :--- | :--- |
| Runtime script | [scripts/agy_goals.py](scripts/agy_goals.py) | Status bar, hooks, setup |
| Lifecycle hooks | [hooks.json](hooks.json) | Session, turn, edit, stop |
| Goal verifier | [agents/task-verifier.md](agents/task-verifier.md) | Read-only subagent |
| Always-on rule | [rules/AGENTS.md](rules/AGENTS.md) | Active with goal file |
| Slash skill | [skills/goals/SKILL.md](skills/goals/SKILL.md) | `/agy-goals:goals` |

## Local development

```bash
python3 -m unittest discover -s tests
agy plugin validate --strict .
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the live Herdr sibling-pane functional dev test recipe.

## Inspiration

This plugin draws on [wassname/pi-goals](https://github.com/wassname/pi-goals) (outcome-focused goals, user-owned goal wording, review callouts, and fresh read-only verification) and [tintinweb/pi-tasks](https://github.com/tintinweb/pi-tasks) (compact persistent task bar), adapted for Antigravity CLI's `statusLine`, hooks, and subagents.

<!-- Drafted with Antigravity (Gemini) -->
