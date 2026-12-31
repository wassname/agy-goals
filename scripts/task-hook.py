#!/usr/bin/env python3
"""Lifecycle hooks (SessionStart, PreInvocation, PreToolUse, Stop) for agy-tasks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tasklib import (
    find_recent_verifier_pass,
    find_task_file,
    is_task_file_path,
    parse_task_doc,
    parse_task_text,
)

REMIND_STEP_INTERVAL = 12
MARKS = {"in_progress": "[/]", "blocked": "[!]", "pending": "[ ]", "done": "[x]", "skipped": "[-]"}


def emit(obj: dict) -> int:
    sys.stdout.write(json.dumps(obj) + "\n")
    return 0


def summarize(rel: str, doc: dict, max_lines: int = 12) -> str:
    goals, stmt = doc["goals"], doc["goal_statement"]
    done = sum(1 for g in goals if g["status"] == "done")
    lines = [f"Goal ({rel}, {done}/{len(goals)} done): {stmt}" if stmt else f"Active goals in `{rel}` ({done}/{len(goals)} done):"]
    emitted = 0
    for g in goals:
        if g["status"] in ("done", "skipped"):
            continue
        if emitted >= max_lines:
            lines.append("- ...")
            break
        lines.append(f"- {MARKS.get(g['status'], '[ ]')} {g['title']}")
        emitted += 1
        for t in g["tasks"]:
            if t["status"] not in ("done", "skipped") and emitted < max_lines:
                lines.append(f"  - {MARKS.get(t['status'], '[ ]')} {t['title']}")
                emitted += 1
    if doc["needs_you"]:
        lines.append(f"Needs you: {doc['needs_you']}")
    if doc["you_should_know"]:
        lines.append(f"You should know: {doc['you_should_know']}")
    return "\n".join(lines)


def simulate_edit(tool: str, args: dict, before: str) -> str | None:
    if tool == "write_file" and isinstance(args.get("Content"), str):
        return before + args["Content"] if args.get("Append") else args["Content"]
    if tool == "edit_file":
        edits = args.get("Edits")
        if isinstance(edits, list) and edits:
            out = before
            for e in edits:
                if isinstance(e, dict) and isinstance(e.get("Target"), str) and isinstance(e.get("Replacement"), str):
                    out = out.replace(e["Target"], e["Replacement"])
            return out
        if isinstance(args.get("Target"), str) and isinstance(args.get("Replacement"), str) and args["Target"] in before:
            return before.replace(args["Target"], args["Replacement"])
    return None


def handle_pre_tool_use(payload: dict) -> dict:
    tc = payload.get("toolCall") or {}
    tool, args = str(tc.get("name") or ""), tc.get("args") or {}
    raw_path = args.get("Path")
    if tool not in ("edit_file", "write_file") or not isinstance(raw_path, str):
        return {"decision": "allow"}
    path = Path(raw_path)
    if not is_task_file_path(path) or not path.is_file():
        return {"decision": "allow"}
    try:
        before_text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {"decision": "allow"}
    after_text = simulate_edit(tool, args, before_text)
    if after_text is None:
        return {"decision": "allow"}

    before, after = parse_task_text(before_text), parse_task_text(after_text)
    b_goals = {g["title"]: g["status"] for g in before["goals"]}
    a_goals = {g["title"]: g["status"] for g in after["goals"]}

    newly_done = [t for t, s in a_goals.items() if s == "done" and b_goals.get(t, "pending") != "done"]
    if newly_done:
        ok, why = find_recent_verifier_pass(str(payload.get("transcriptPath") or ""), str(payload.get("conversationId") or ""))
        if not ok:
            return {
                "decision": "deny",
                "reason": (
                    f"Cannot mark level-1 goal [x] ({'; '.join(newly_done[:2])}): {why}. "
                    "Invoke the read-only `task-verifier` subagent to check git diff and cited files "
                    "and return `VERDICT: PASS` before ticking [x]."
                ),
            }

    stmt_changed = bool(before["goal_statement"]) and before["goal_statement"] != after["goal_statement"]
    altered = [t for t in b_goals if t not in a_goals]
    if stmt_changed or altered:
        parts = (["edits `# Goal`"] if stmt_changed else []) + ([f"rewrites/removes level-1 goal(s): {'; '.join(altered[:2])}"] if altered else [])
        return {"decision": "ask", "reason": f"This edit to `{path.name}` {' and '.join(parts)}. Confirm to allow."}

    return {"decision": "allow"}


def load_state(path: Path | None) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path else {}
    except Exception:
        return {}


def save_state(path: Path | None, state: dict) -> None:
    if not path:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return emit({})

    event = payload.get("hookEventName") or ""
    if event == "PreToolUse":
        return emit(handle_pre_tool_use(payload))

    ws = payload.get("workspacePaths") or []
    cwd_str = payload.get("cwd") or (ws[0] if ws else "")
    if not cwd_str:
        return emit({})
    cwd, proj = Path(cwd_str), (Path(ws[0]) if ws else None)
    task_file = find_task_file(cwd, proj)
    if not task_file:
        return emit({})

    doc = parse_task_doc(task_file)
    flat = doc["flat"]
    if not flat and not doc["goal_statement"]:
        return emit({})
    try:
        rel = str(task_file.relative_to(cwd))
    except ValueError:
        rel = task_file.name

    in_prog = [i for i in flat if i["status"] == "in_progress"]
    has_open = any(i["status"] in ("in_progress", "blocked", "pending") for i in flat) or (doc["goal_statement"] and not flat)
    art_dir = payload.get("artifactDirectoryPath")
    state_file = (Path(art_dir) / "scratch/.agy_tasks_hook_state.json") if art_dir else None
    conv_id = str(payload.get("conversationId") or "default")
    try:
        mtime = task_file.stat().st_mtime_ns
    except OSError:
        mtime = 0

    if event == "SessionStart" and has_open:
        state = load_state(state_file)
        state[conv_id] = {"mtime_ns": mtime, "step_idx": 0}
        save_state(state_file, state)
        msg = summarize(rel, doc) + f"\nThe user's goal outranks summaries. Keep `{rel}` updated as you work."
        return emit({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]})

    if event == "PreInvocation" and has_open and int(payload.get("invocationNum") or 0) == 0:
        step_idx = int(payload.get("initialNumSteps") or 0)
        state = load_state(state_file)
        prev = state.get(conv_id) or {}
        if prev.get("mtime_ns") is None:
            state[conv_id] = {"mtime_ns": mtime, "step_idx": step_idx}
            save_state(state_file, state)
            return emit({})
        changed = prev["mtime_ns"] != mtime
        stale = (step_idx - int(prev.get("step_idx", step_idx))) >= REMIND_STEP_INTERVAL
        if not (changed or stale):
            return emit({})
        state[conv_id] = {"mtime_ns": mtime, "step_idx": step_idx}
        save_state(state_file, state)
        prefix = f"`{rel}` was edited (if by the user, their text stands). " if changed else "Step back and check the goal. "
        return emit({"injectSteps": [{"systemMessage": {"systemMessage": prefix + summarize(rel, doc)}}]})

    if event == "Stop" and in_prog and not payload.get("continuationActive") and payload.get("terminationReason") == "NO_TOOL_CALL" and payload.get("fullyIdle") is not False:
        titles = "; ".join(i["title"] for i in in_prog[:3])
        return emit({
            "decision": "continue",
            "reason": (
                f"`{rel}` still has in-progress item(s): {titles}. "
                "If a background job or subagent will wake you, name it and stop. "
                "If waiting on the user, add a `Needs you: <question> (default: ...)` line and act on your default. "
                f"Otherwise take the next step or update `{rel}` (`[x]`, `[!]`, or `[ ]`)."
            ),
        })

    return emit({})


if __name__ == "__main__":
    raise SystemExit(main())
