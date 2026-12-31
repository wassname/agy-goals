# Developing `agy-goals`

## Fast checks (every edit)

```bash
python3 -m unittest discover -s tests -v
agy plugin validate --strict .
```

## Live functional dev test (Herdr sibling `agy` pane)

Unit tests verify parser and hook JSON contracts, but do not test real `agy` TUI rendering, width clipping, or hook discovery. When changing `statusline`, `hooks.json`, `SKILL.md`, or `task-verifier.md`, run a live smoke test in a sibling Herdr pane (`HERDR_ENV=1`):

1. Pick a **trusted workspace** already in `~/.gemini/antigravity-cli/settings.json` (`trustedWorkspaces`) so startup does not block on the Workspace Trust prompt.
2. Split a sibling pane without stealing focus and start a fresh `agy` session:
   ```bash
   herdr pane split --pane "$HERDR_PANE_ID" --direction right --cwd "$PWD" --no-focus
   sleep 1.5
   herdr agent start agy-goals-smoke --kind agy --pane <pane-id>
   ```
3. Verify the initial bottom bar renders cleanly:
   ```bash
   herdr agent read <pane-id> --source visible | tail -n 15
   ```
4. Send a smoke-test prompt via `herdr-chat send agy-goals-smoke "..." --wait --timeout 120000` (pass `--no-reply` or tell the peer not to call back if unneeded) to verify:
   - `SessionStart` injected the active goal file, and `/agy-goals:goals` + `task-verifier` are discovered.
   - `PreToolUse` denies an unverified level-1 `[x]` edit and allows sub-tasks / `<!-- paused -->`.
   - `herdr agent read <pane-id> --source visible` shows the live status bar updating (for example `goals.md (paused)` and zero right-edge clipping).
5. Close the temporary pane you created when finished:
   ```bash
   herdr pane close <pane-id>
   ```

## Guardrails

- Never spawn headless `agy -p` inside hooks or tests.
- Keep all runtime code in [scripts/agy_goals.py](scripts/agy_goals.py) using only the Python standard library.
- Keep `statusline` hard-capped at 5 lines and exiting `0` on any malformed input.
