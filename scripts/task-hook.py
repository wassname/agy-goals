#!/usr/bin/env python3
"""Lifecycle hooks (SessionStart, PreInvocation, PreToolUse, Stop) for agy-tasks.

Strict camelCase protojson contract:
- SessionStart: injects open goals from task.md / goals.md.
- PreInvocation: catches manual user edits and periodic check-ins (turn start only).
- PreToolUse (edit_file|write_file):
    * Denies flipping any level-1 user goal to [x] unless a real task-verifier subagent
      returned VERDICT: PASS with cited file/diff checks in transcript.jsonl.
    * Prompts ("ask") if the agent tries to alter the # Goal statement or level-1 goal text.
- Stop: nudges once if an item is left in progress ([/]).
"""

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


def emit(obj: dict) -> int:
    sys.stdout.write(json.dumps(obj) + "\n")
    return 0


def format_doc_summary(rel: str, doc: dict, max_lines: int = 12) -> str:
    goals: list[dict] = doc.get("goals") or []
    stmt: str = doc.get("goal_statement") or ""
    mark_map = {
        "in_progress": "[/]",
        "blocked": "[!]",
        "pending": "[ ]",
        "done": "[x]",
        "skipped": "[-]",
    }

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
    if doc.get("needs_you"):
        lines.append(f"Needs you: {doc['needs_you']}")
    if doc.get("you_should_know"):
        lines.append(f"You should know: {doc['you_should_know']}")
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


def simulate_proposed_text(tool_name: str, args: dict, current_text: str) -> str | None:
    if tool_name == "write_file":
        content = args.get("Content")
        if not isinstance(content, str):
            return None
        if args.get("Append"):
            return current_text + content
        return content

    if tool_name == "edit_file":
        edits = args.get("Edits")
        if isinstance(edits, list) and edits:
            proposed = current_text
            for e in edits:
                if not isinstance(e, dict):
                    continue
                tgt = e.get("Target")
                rep = e.get("Replacement")
                if isinstance(tgt, str) and isinstance(rep, str) and tgt in proposed:
                    proposed = proposed.replace(tgt, rep)
            return proposed
        tgt = args.get("Target")
        rep = args.get("Replacement")
        if isinstance(tgt, str) and isinstance(rep, str) and tgt in current_text:
            return current_text.replace(tgt, rep)
    return None


def handle_pre_tool_use(payload: dict) -> dict:
    tc = payload.get("toolCall") or {}
    tool_name = str(tc.get("name") or "")
    if tool_name not in ("edit_file", "write_file"):
        return {"decision": "allow"}

    args = tc.get("args") or {}
    raw_path = args.get("Path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return {"decision": "allow"}

    target_path = Path(raw_path)
    if not is_task_file_path(target_path):
        return {"decision": "allow"}

    # Creating a brand-new task/goals file is allowed directly.
    if not target_path.is_file():
        return {"decision": "allow"}

    try:
        before_text = target_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {"decision": "allow"}

    after_text = simulate_proposed_text(tool_name, args, before_text)
    if after_text is None:
        return {"decision": "allow"}

    before = parse_task_text(before_text)
    after = parse_task_text(after_text)

    before_by_title = {g["title"]: g["status"] for g in before["goals"]}
    after_by_title = {g["title"]: g["status"] for g in after["goals"]}

    # Gate 1: Any level-1 user goal flipped from non-done to done ([x]) requires task-verifier PASS.
    newly_completed: list[str] = []
    for title, status in after_by_title.items():
        if status == "done" and before_by_title.get(title, "pending") != "done":
            newly_completed.append(title)

    if newly_completed:
        ok, detail = find_recent_verifier_pass(
            str(payload.get("transcriptPath") or ""),
            str(payload.get("conversationId") or ""),
            newly_completed[0],
        )
        if not ok:
            goal_list = "; ".join(newly_completed[:2])
            return {
                "decision": "deny",
                "reason": (
                    f"Cannot mark level-1 user goal [x] ({goal_list}) without a fresh read-only "
                    f"task-verifier PASS ({detail}). Invoke the `task-verifier` subagent to inspect "
                    "`git diff` and cited evidence files and reply with `VERDICT: PASS` plus at least "
                    'one `- path/to/file: "quote" -> observation` check before ticking [x].'
                ),
            }

    # Gate 2: Modifying the existing # Goal statement or deleting/rewriting an existing level-1 goal
    # prompts the user instead of silently overwriting user-owned goals (like pi-goals keepPage).
    stmt_changed = bool(before["goal_statement"]) and (
        before["goal_statement"] != after["goal_statement"]
    )
    removed_or_renamed = [t for t in before_by_title if t not in after_by_title]
    if stmt_changed or removed_or_renamed:
        why_parts: list[str] = []
        if stmt_changed:
            why_parts.append("changes the user-owned `# Goal` statement")
        if removed_or_renamed:
            why_parts.append(
                f"rewrites/removes level-1 user goal(s): {'; '.join(removed_or_renamed[:2])}"
            )
        return {
            "decision": "ask",
            "reason": f"This edit to `{target_path.name}` {' and '.join(why_parts)}. Confirm to allow.",
        }

    return {"decision": "allow"}


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return emit({})

    event = payload.get("hookEventName") or ""

    if event == "PreToolUse":
        return emit(handle_pre_tool_use(payload))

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
