#!/usr/bin/env python3
"""Compact multi-line goal + task widget for Antigravity CLI statusLine.

Shows ONLY persistent workspace goals/tasks (goals.md / task.md / .agents/tasks.md)
and modern .pi/goals/*.md files so it never duplicates Antigravity's built-in
ephemeral `update_steps` panel above the prompt.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

from tasklib import (
    find_task_file,
    parse_modern_pi_goal,
    parse_task_doc,
)

# ANSI styles (basic terminal colors — adapts cleanly to dark & colorblind-friendly themes)
RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
RED = "\033[31m"
MAGENTA = "\033[35m"

MAX_DETAIL_LINES = 5
MAX_SUBTASKS_PER_GOAL = 3
MAX_TICKS = 20


def glyph_for(status: str) -> tuple[str, str]:
    if status == "done":
        return "✔", GREEN
    if status == "in_progress":
        return "✳", YELLOW + BOLD
    if status in ("failed", "blocked"):
        return "✖", RED + BOLD
    if status == "skipped":
        return "–", DIM
    return "◻", CYAN


def trunc(text: str, width: int) -> str:
    if width <= 4 or len(text) <= width:
        return text
    return text[: max(1, width - 1)] + "…"


def osc8_link(path: Path | None, label: str) -> str:
    if not path:
        return label
    uri = "file://" + quote(str(path.resolve()), safe="/:")
    return f"\033]8;;{uri}\033\\{label}\033]8;;\033\\"


def tick_strip(items: list[dict[str, str]], cap: int = MAX_TICKS) -> str:
    bar = "".join(
        f"{col}{g}{RESET}" for g, col in (glyph_for(i["status"]) for i in items[:cap])
    )
    if len(items) > cap:
        bar += f"{DIM}+{len(items) - cap}{RESET}"
    return bar


def is_active(status: str) -> bool:
    return status in ("in_progress", "blocked", "failed")


def render_goal_doc(
    label: str,
    doc: dict,
    width: int,
    link_path: Path | None = None,
) -> list[str]:
    goals: list[dict] = doc.get("goals") or []
    goal_stmt: str = doc.get("goal_statement") or ""
    needs_you: str = doc.get("needs_you") or ""
    ysk: str = doc.get("you_should_know") or ""

    if not goals and not goal_stmt and not needs_you and not ysk:
        return []

    title_text = osc8_link(link_path, f"{BOLD}{label}{RESET}")

    lines: list[str] = []
    if not goals:
        stmt_w = max(16, width - len(label) - 6)
        header = f"{CYAN}●{RESET} {title_text}"
        if goal_stmt:
            header += f"  {DIM}│{RESET} {trunc(goal_stmt, stmt_w)}"
        lines.append(header)
    else:
        total = len(goals)
        done = sum(1 for g in goals if g["status"] == "done")
        active_goals = [g for g in goals if is_active(g["status"])]
        pending_goals = [g for g in goals if g["status"] == "pending"]

        promoted: list[dict] = []
        still_pending: list[dict] = []
        for g in pending_goals:
            if any(is_active(t["status"]) for t in g.get("tasks") or []):
                promoted.append(g)
            else:
                still_pending.append(g)
        active_goals = active_goals + promoted
        pending_goals = still_pending

        ticks = tick_strip(goals)
        dot_col = (
            GREEN
            if (not active_goals and not pending_goals)
            else (YELLOW if active_goals else CYAN)
        )

        prefix_len = 2 + len(label) + 2 + min(total, MAX_TICKS) + 2 + len(f"{done}/{total}")
        header = f"{dot_col}●{RESET} {title_text}  {ticks}  {DIM}{done}/{total}{RESET}"
        if goal_stmt and width - prefix_len > 18:
            stmt_w = width - prefix_len - 4
            header += f"  {DIM}│{RESET} {trunc(goal_stmt, stmt_w)}"
        lines.append(header)

        if active_goals or pending_goals:
            detail_used = 0
            ordered_open = active_goals + pending_goals
            hidden_goals = 0

            for idx, g in enumerate(ordered_open):
                if detail_used >= MAX_DETAIL_LINES:
                    hidden_goals = len(ordered_open) - idx
                    break

                subtasks: list[dict] = g.get("tasks") or []
                g_glyph, g_col = glyph_for(g["status"])
                sub_suffix = ""
                sub_plain_len = 0
                if subtasks:
                    st_done = sum(1 for t in subtasks if t["status"] == "done")
                    st_ticks = tick_strip(subtasks, cap=10)
                    sub_suffix = f"  {st_ticks} {DIM}{st_done}/{len(subtasks)}{RESET}"
                    sub_plain_len = (
                        2 + min(len(subtasks), 10) + 1 + len(f"{st_done}/{len(subtasks)}")
                    )

                max_g_title = max(16, width - 6 - sub_plain_len)
                g_title = trunc(g["title"], max_g_title)
                if is_active(g["status"]) or g in promoted:
                    lines.append(f"  {g_col}{g_glyph}{RESET} {BOLD}{g_title}{RESET}{sub_suffix}")
                else:
                    lines.append(f"  {g_col}{g_glyph}{RESET} {g_title}{sub_suffix}")
                detail_used += 1

                expand_subtasks = subtasks and (
                    is_active(g["status"]) or g in promoted or (not active_goals and idx == 0)
                )
                if expand_subtasks:
                    open_subs = [t for t in subtasks if is_active(t["status"])] + [
                        t for t in subtasks if t["status"] == "pending"
                    ]
                    room = min(MAX_SUBTASKS_PER_GOAL, MAX_DETAIL_LINES - detail_used)
                    for t in open_subs[:room]:
                        t_glyph, t_col = glyph_for(t["status"])
                        t_title = trunc(t["title"], max(16, width - 8))
                        if t["status"] == "in_progress":
                            lines.append(f"    {t_col}{t_glyph}{RESET} {BOLD}{t_title}{RESET}")
                        else:
                            lines.append(f"    {t_col}{t_glyph}{RESET} {DIM}{t_title}{RESET}")
                        detail_used += 1
                    extra_subs = len(open_subs) - min(len(open_subs), room)
                    if extra_subs > 0 and detail_used < MAX_DETAIL_LINES:
                        lines.append(f"    {DIM}+{extra_subs} more tasks{RESET}")
                        detail_used += 1

            if hidden_goals > 0:
                lines.append(f"  {DIM}+{hidden_goals} more goals{RESET}")

    # Compact user callouts (Needs you / You should know)
    if needs_you:
        lines.append(
            f"  {MAGENTA}{BOLD}? Needs you:{RESET} {trunc(needs_you, max(16, width - 16))}"
        )
    if ysk:
        lines.append(
            f"  {CYAN}ⓘ You should know:{RESET} {DIM}{trunc(ysk, max(16, width - 22))}{RESET}"
        )

    return lines


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0

    ws = payload.get("workspace") or {}
    cwd_str = ws.get("current_dir") or payload.get("cwd") or os.getcwd()
    proj_str = ws.get("project_dir")
    cwd = Path(cwd_str)
    proj = Path(proj_str) if proj_str else None
    width = int(payload.get("terminal_width") or 100)

    out_lines: list[str] = []

    # 1. Persistent workspace goals.md / task.md
    task_file = find_task_file(cwd, proj)
    if task_file:
        doc = parse_task_doc(task_file)
        try:
            rel = str(task_file.relative_to(cwd))
        except ValueError:
            rel = task_file.name
        out_lines.extend(render_goal_doc(rel, doc, width, link_path=task_file))

    # 2. Optional modern .pi/goals summary
    goal = parse_modern_pi_goal(cwd, proj)
    if goal:
        tail = (
            f"? {goal['needs']}"
            if goal["needs"]
            else (f"ⓘ {goal['ysk']}" if goal.get("ysk") else (f"→ {goal['now']}" if goal["now"] else ""))
        )
        body = f"{goal['title']} · {tail}" if tail else goal["title"]
        out_lines.append(
            f"{MAGENTA}◆{RESET} {DIM}goal{RESET} {trunc(body, max(20, width - 10))}"
        )

    if out_lines:
        sys.stdout.write("\n".join(out_lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
