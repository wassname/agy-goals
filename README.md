# agy-tasks

Plain-markdown goal and task tracking for Google Antigravity CLI (`agy`), with no MCP server and no third-party dependencies.

Put a `goals.md` (or `task.md`) file in your repository. The plugin pins your goal statement, active tasks, and review callouts in a clickable bar below the prompt. Lifecycle hooks keep the agent aligned across sessions, and a tool hook blocks top-level goal tick-offs until a fresh read-only subagent verifies the diff and cited files.

## What it looks like

Given a `goals.md` at your repository root:

```markdown
# Goal
Find metastable steering states at layer 16 and verify they stay coherent longer than baseline.

- [x] Set up clean eval harness
  - [x] Fix prompt template
- [/] Map metastable directions across layers 12-20
  - [x] Load dataset & verify baseline
  - [/] Sweep layer 16 steering alpha
  - [ ] Compare against null baseline
- [ ] Write demo & log result to RESEARCH_JOURNAL.md
  - [ ] Generate side-by-side transcripts
  - [ ] Log numbers to journal

## Log
- 2026-12-31: Baseline verified in `outputs/baseline.json`.
- You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
- Needs you: include layer 20 too? (default: finish layer 16 first)
```

Antigravity CLI renders this below your default status bar, capped at five lines total:

```text
goals.md  ✓▸◻  1/3  │ Find metastable steering states at layer 16 and verify they stay coherent…
  ▸ Map metastable directions across layers 12-20  ✓▸◻ 1/3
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
python3 ~/.gemini/config/plugins/agy-tasks/scripts/enable-statusline.py
```

3. Restart `agy` (for example `agy -c`) so the status bar, hooks, rule, skill, and verifier subagent load.

To remove later:

```bash
python3 ~/.gemini/config/plugins/agy-tasks/scripts/enable-statusline.py --disable
agy plugin uninstall agy-tasks
```

## How to use

Run `/tasklist` inside an `agy` session to draft a `goals.md` with the agent, or create `goals.md` (or `task.md`) by hand in your repository root. Once the file exists, the status bar and hooks activate automatically with no extra commands.

- Edit `# Goal` or level-1 checkboxes directly at any time. The agent sees your changes on the next turn and must ask for confirmation before altering your goal wording.
- Let the agent manage indented sub-tasks, `## Log` entries, and `Needs you: <question> (default: ...)` lines while it works.
- When the agent tries to tick a level-1 goal `[x]`, the `PreToolUse` hook denies the edit until the read-only `task-verifier` subagent inspects `git diff` and cited files and replies `VERDICT: PASS`. Any `YOU SHOULD KNOW:` tradeoff flagged by `task-verifier` goes into `## Log` and surfaces in the bottom bar.
- For unattended loops, pair `goals.md` with Antigravity's built-in `/schedule` or `/goal` commands.

## File format

The plugin walks up from the current directory to the `.git` root looking for `goals.md`, `goal.md`, `task.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`, or `.agents/task.md`.

- The top `# Goal` paragraph holds your short goal statement.
- First-level checkboxes (`- [ ]`) hold user goals or milestones.
- Indented checkboxes (`  - [ ]`) hold agent sub-tasks under each goal.
- Optional `## Log` or `## Appendix` sections at the bottom hold dated evidence links, `Needs you:` questions, and `You should know:` notes from `task-verifier`.

Checkbox glyphs in the status bar: `[ ]` open (`◻`), `[/]` active (`▸`), `[x]` done (`✓`), `[!]` blocked (`!`), `[-]` skipped (`–`).

## Bundled components

| Component | Entry point | Scope |
| :--- | :--- | :--- |
| Status widget | [scripts/statusline.py](scripts/statusline.py) | CLI status bar |
| Lifecycle hooks | [hooks.json](hooks.json) | Session, turn, edit, stop |
| Goal verifier | [agents/task-verifier.md](agents/task-verifier.md) | Read-only subagent |
| Always-on rule | [rules/AGENTS.md](rules/AGENTS.md) | Active with `goals.md` / `task.md` |
| Slash skill | [skills/tasklist/SKILL.md](skills/tasklist/SKILL.md) | `/tasklist` |
| Setup helper | [scripts/enable-statusline.py](scripts/enable-statusline.py) | Edits `settings.json` |

The status widget reads your goals file and renders up to five monochrome lines below the prompt. The hook script ([scripts/task-hook.py](scripts/task-hook.py)) injects open goals at `SessionStart`, checks for manual edits or periodic drift at turn start (`PreInvocation`, preserving prompt cache), gates level-1 `[x]` ticks and goal rewrites in `PreToolUse`, and nudges once on `Stop` if a `[/]` item is still open.

## Local development

```bash
python3 -m unittest discover -s tests
agy plugin validate --strict .
```

<details>
<summary>How to cite</summary>

```bibtex
@software{wassname_agy_tasks_2026,
  author  = {wassname},
  title   = {agy-tasks: Plain-markdown goal and task tracking plugin for Google Antigravity CLI},
  year    = {2026},
  version = {0.1.0},
  url     = {https://github.com/wassname/agy-tasks}
}
```

</details>

<!-- Drafted with Antigravity (Gemini) -->
