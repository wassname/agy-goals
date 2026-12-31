#!/usr/bin/env python3
"""Lifecycle hooks (SessionStart, PreInvocation, Stop) for agy-tasks.

Strict camelCase protojson contract; returns {} whenever no task.md is active.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tasklib import find_task_file, parse_task_doc

REMIND_STEP_INTERVAL = 12


def emit(obj: dict) -> int:
    sys.stdout.write(json.dumps(obj) + "\n")
    return 0


def format_doc_summary(rel: str, doc: dict, max_lines: int = 12) -> str:
    goals: list[dict] = doc.get("goals") or []
    stmt: str = doc.get("goal_statement") or ""
    mark_map = {"in_progress": "[/]", "blocked": "[!]", "pending": "[ ]", "done": "[x]", "skipped": "[-]"}

    done = sum(1 for g in goals if g["status"] == "done")
    total = len(goals)
    lines: list[str] = []
    if stmt:
        lines.append(f"Goal ({rel}, {done}/{total} done): {stmt}")
    else:
        lines.append(f"Active goals in `{rel}` ({done}/{total} done):")

    emitted = 0
    for g in goals:
        if g["status"] in ("done", "skipped"):
            continue
        if emitted >= max_lines:
            lines.append("- ...")
            break
        lines.append(f"- {mark_map.get(g['status'], '[ ]')} {g['title']}")
        emitted += 1
        for t in g.get("tasks") or []:
            if t["status"] in ("done", "skipped"):
                continue
            if emitted >= max_lines:
                break
            lines.append(f"  - {mark_map.get(t['status'], '[ ]')} {t['title']}")
            emitted += 1
    return "\n".join(lines)


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(path: Path, state: dict) -> None:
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
    cwd_str = payload.get("cwd") or ((payload.get("workspacePaths") or [""])[0])
    if not cwd_str:
        return emit({})

    cwd = Path(cwd_str)
    proj_paths = payload.get("workspacePaths") or []
    proj = Path(proj_paths[0]) if proj_paths else None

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
    blocked = [i for i in flat if i["status"] == "blocked"]
    pending = [i for i in flat if i["status"] == "pending"]
    has_open = bool(in_prog or blocked or pending or (doc["goal_statement"] and not flat))

    if event == "SessionStart":
        if not has_open:
            return emit({})
        art_dir = payload.get("artifactDirectoryPath")
        conv_id = str(payload.get("conversationId") or "default")
        if art_dir:
            try:
                mtime_ns = task_file.stat().st_mtime_ns
            except OSError:
                mtime_ns = 0
            state_file = Path(art_dir) / "scratch" / ".agy_tasks_hook_state.json"
            state = load_state(state_file)
            state[conv_id] = {"mtime_ns": mtime_ns, "step_idx": 0}
            save_state(state_file, state)
        msg = (
            format_doc_summary(rel, doc)
            + f"\nKeep `{rel}` updated (top-level = user goals, sub-items = tasks)."
        )
        return emit({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]})

    if event == "PreInvocation":
        if int(payload.get("invocationNum") or 0) != 0 or not has_open:
            return emit({})

        conv_id = str(payload.get("conversationId") or "default")
        step_idx = int(payload.get("initialNumSteps") or 0)
        art_dir = payload.get("artifactDirectoryPath")
        try:
            mtime_ns = task_file.stat().st_mtime_ns
        except OSError:
            mtime_ns = 0

        state_file = Path(art_dir) / "scratch" / ".agy_tasks_hook_state.json" if art_dir else None
        state = load_state(state_file) if state_file else {}
        prev = state.get(conv_id) or {}
        prev_mtime = prev.get("mtime_ns")

        if prev_mtime is None:
            if state_file:
                state[conv_id] = {"mtime_ns": mtime_ns, "step_idx": step_idx}
                save_state(state_file, state)
            return emit({})

        prev_step = int(prev.get("step_idx", step_idx))
        file_changed = prev_mtime != mtime_ns
        stale_enough = (step_idx - prev_step) >= REMIND_STEP_INTERVAL

        if not file_changed and not stale_enough:
            return emit({})

        if state_file:
            state[conv_id] = {"mtime_ns": mtime_ns, "step_idx": step_idx}
            save_state(state_file, state)

        prefix = f"`{rel}` was updated. " if file_changed else "Goal check-in. "
        msg = prefix + format_doc_summary(rel, doc)
        return emit({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]})

    if event == "Stop":
        if payload.get("continuationActive"):
            return emit({})
        if payload.get("terminationReason") != "NO_TOOL_CALL":
            return emit({})
        if payload.get("fullyIdle") is False:
            return emit({})
        if not in_prog:
            return emit({})

        titles = "; ".join(i["title"] for i in in_prog[:3])
        return emit(
            {
                "decision": "continue",
                "reason": (
                    f"`{rel}` still has in-progress item(s): {titles}. "
                    f"Before stopping, either complete them or update their checkbox in `{rel}` "
                    "(`[x]` done, `[!]` blocked, or `[ ]` paused)."
                ),
            }
        )

    return emit({})


if __name__ == "__main__":
    raise SystemExit(main())
