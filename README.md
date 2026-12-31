# agy-tasks

Zero-MCP goal and task tracking for Google Antigravity CLI (`agy`).

Keep a plain-markdown `goals.md` (or `task.md`) in your workspace. This plugin renders your active goal statement, open goals, sub-tasks, and `Needs you` / `You should know` callouts in a clickable multi-line bar below the prompt, reminds the agent across sessions and manual edits, and enforces a read-only verifier subagent via `PreToolUse` before any top-level goal can be marked done.

## What it looks like

Given a `goals.md` (or `task.md`) at your repository root:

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

Antigravity CLI renders this below your default status bar:

```text
● goals.md  ✔✳◻  1/3  │ Find metastable steering states at layer 16 and verify they stay coherent…
  ✳ Map metastable directions across layers 12-20  ✔✳◻ 1/3
    ✳ Sweep layer 16 steering alpha
    ◻ Compare against null baseline
  ◻ Write demo & log result to RESEARCH_JOURNAL.md  ◻◻ 0/2
  ? Needs you: include layer 20 too? (default: finish layer 16 first)
  ⓘ You should know: (from task-verifier) baseline used greedy decoding while sweep used temp 0.7.
```

- `goals.md` / `task.md` is a clickable terminal hyperlink (OSC 8 `file://` URI) that opens the file in your editor.
- Completed top-level goals and completed sub-tasks collapse automatically. When all goals finish, the widget shrinks to one green summary line.
- Everything below `## Log` or `## Appendix` (also `## Notes` and `## Evidence`) is ignored by the checklist parser, while `Needs you:` and `You should know:` lines surface directly in the bottom bar.
- When a workspace has no goals/tasks file, the bottom bar stays silent so it never duplicates Antigravity's built-in `update_steps` panel above the prompt.

## Install

Requires Python 3.10+ (standard library only, zero third-party packages).

1. Install the plugin from GitHub:

```bash
agy plugin install https://github.com/wassname/agy-tasks
```

2. Wire the status bar script into `~/.gemini/antigravity-cli/settings.json` (with `stack_with_default: true` so your built-in model and quota line stays above it):

```bash
python3 ~/.gemini/config/plugins/agy-tasks/scripts/enable-statusline.py
```

3. Restart `agy` (for example `agy -c`) so the new `statusLine`, hooks, rule, skill, and subagent load.

To disable or remove later:

```bash
python3 ~/.gemini/config/plugins/agy-tasks/scripts/enable-statusline.py --disable
agy plugin uninstall agy-tasks
```

## File layout and conventions

The plugin walks up from `cwd` to `.git` root looking for `goals.md`, `goal.md`, `task.md`, `tasks.md`, `TASKS.md`, `.agents/goals.md`, `.agents/tasks.md`, or `.agy/tasks.md`:

- **Top `# Goal` paragraph**: user-owned short goal statement.
- **Level-1 checkboxes (`- [ ]`)**: user-owned goals or milestones.
- **Indented checkboxes (`  - [ ]`)**: agent-managed sub-tasks under each goal.
- **`## Log` / `## Appendix`**: dated evidence links, decisions, and `Needs you:` / `You should know:` callouts.

Checkbox states: `[ ]` open (`◻`), `[/]` active (`✳`), `[x]` verified done (`✔`), `[!]` blocked or needs user (`✖`), `[-]` skipped (`–`).

## What is bundled

| Component | Entry point | Scope |
| :--- | :--- | :--- |
| Status widget | [scripts/statusline.py](scripts/statusline.py) | CLI status bar |
| Lifecycle hooks | [hooks.json](hooks.json) | Session, turn, edit, stop |
| Goal verifier | [agents/task-verifier.md](agents/task-verifier.md) | Read-only subagent |
| Always-on rule | [rules/AGENTS.md](rules/AGENTS.md) | Active with `goals.md` / `task.md` |
| Slash skill | [skills/tasklist/SKILL.md](skills/tasklist/SKILL.md) | `/tasklist` |
| Setup helper | [scripts/enable-statusline.py](scripts/enable-statusline.py) | Edits `settings.json` |

- **Status widget** reads `goals.md` / `task.md` and prints the clickable multi-line bar plus `Needs you:` and `You should know:` callouts below the prompt.
- **Lifecycle hooks** ([scripts/task-hook.py](scripts/task-hook.py)) run `SessionStart` to inject open goals, `PreInvocation` at turn start (`invocationNum == 0`, preserving prompt cache) to catch manual edits or check in every 12 steps, `PreToolUse` on `edit_file|write_file` to deny level-1 `[x]` edits until `task-verifier` passes (and prompt for confirmation if `# Goal` or level-1 wording changes), and `Stop` to nudge once if any `[/]` item is still open.
- **Goal verifier** is a fresh read-only subagent (`read_file` and sandboxed `run_command` for `git diff` / tests) that must reply with `VERDICT: PASS` before `PreToolUse` unlocks `[x]` on a level-1 goal, and can emit a `YOU SHOULD KNOW:` line for real tradeoffs or risks the main agent copies into `## Log`.
- **Rule and skill** teach the agent the `goals.md` / `task.md` format and add `/tasklist` to create, audit, verify, or prune goals.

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
  title   = {agy-tasks: Zero-MCP markdown goal and task tracking plugin for Google Antigravity CLI},
  year    = {2026},
  version = {0.1.0},
  url     = {https://github.com/wassname/agy-tasks}
}
```

</details>

<!-- Drafted with Antigravity (Gemini) -->
