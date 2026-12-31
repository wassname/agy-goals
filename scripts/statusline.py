#!/usr/bin/env python3
"""Compact multi-line goal widget for Antigravity CLI statusLine.

Renders persistent workspace goals.md / task.md below the prompt with a clickable
OSC 8 link, collapsed done items, and Needs you / You should know callouts.
Stays silent when no workspace goals file exists (never duplicates built-in steps).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

from tasklib import find_task_file, parse_task_doc

RESET, DIM, BOLD = "\033[0m", "\033[2m", "\033[1m"
GREEN, YELLOW, CYAN, RED, MAGENTA = "\033[32m", "\033[33m", "\033[36m", "\033[31m", "\033[35m"

GLYPHS = {
    "done": ("✔", GREEN),
    "in_progress": ("✳", YELLOW + BOLD),
    "blocked": ("✖", RED + BOLD),
    "failed": ("✖", RED + BOLD),
    "skipped": ("–", DIM),
    "pending": ("◻", CYAN),
}
MAX_DETAIL_LINES, MAX_SUBTASKS, MAX_TICKS = 5, 3, 20


def trunc(text: str, width: int) -> str:
    return text if width <= 4 or len(text) <= width else text[: max(1, width - 1)] + "…"


def osc8(path: Path, label: str) -> str:
    uri = "file://" + quote(str(path.resolve()), safe="/:")
    return f"\033]8;;{uri}\033\\{label}\033]8;;\033\\"


def ticks(items: list[dict], cap: int = MAX_TICKS) -> str:
    bar = "".join(f"{GLYPHS.get(i['status'], GLYPHS['pending'])[1]}{GLYPHS.get(i['status'], GLYPHS['pending'])[0]}{RESET}" for i in items[:cap])
    return bar + (f"{DIM}+{len(items) - cap}{RESET}" if len(items) > cap else "")


def is_active(status: str) -> bool:
    return status in ("in_progress", "blocked", "failed")


def render(label: str, doc: dict, width: int, link_path: Path) -> list[str]:
    goals, stmt = doc["goals"], doc["goal_statement"]
    needs, ysk = doc["needs_you"], doc["you_should_know"]
    if not (goals or stmt or needs or ysk):
        return []

    title = osc8(link_path, f"{BOLD}{label}{RESET}")
    lines: list[str] = []

    if not goals:
        hdr = f"{CYAN}●{RESET} {title}"
        if stmt:
            hdr += f"  {DIM}│{RESET} {trunc(stmt, max(16, width - len(label) - 6))}"
        lines.append(hdr)
    else:
        total = len(goals)
        done = sum(1 for g in goals if g["status"] == "done")
        active = [g for g in goals if is_active(g["status"]) or (g["status"] == "pending" and any(is_active(t["status"]) for t in g["tasks"]))]
        pending = [g for g in goals if g["status"] == "pending" and g not in active]
        dot = GREEN if not (active or pending) else (YELLOW if active else CYAN)

        prefix_len = 6 + len(label) + min(total, MAX_TICKS) + len(f"{done}/{total}")
        hdr = f"{dot}●{RESET} {title}  {ticks(goals)}  {DIM}{done}/{total}{RESET}"
        if stmt and width - prefix_len > 18:
            hdr += f"  {DIM}│{RESET} {trunc(stmt, width - prefix_len - 4)}"
        lines.append(hdr)

        used = 0
        ordered = active + pending
        for idx, g in enumerate(ordered):
            if used >= MAX_DETAIL_LINES:
                lines.append(f"  {DIM}+{len(ordered) - idx} more goals{RESET}")
                break
            subs = g["tasks"]
            gg, gc = GLYPHS.get(g["status"], GLYPHS["pending"])
            sub_str, sub_len = "", 0
            if subs:
                sd = sum(1 for t in subs if t["status"] == "done")
                sub_str = f"  {ticks(subs, 10)} {DIM}{sd}/{len(subs)}{RESET}"
                sub_len = 3 + min(len(subs), 10) + len(f"{sd}/{len(subs)}")
            gt = trunc(g["title"], max(16, width - 6 - sub_len))
            lines.append(f"  {gc}{gg}{RESET} {BOLD + gt + RESET if g in active else gt}{sub_str}")
            used += 1

            if subs and (g in active or (not active and idx == 0)):
                open_subs = [t for t in subs if is_active(t["status"])] + [t for t in subs if t["status"] == "pending"]
                room = min(MAX_SUBTASKS, MAX_DETAIL_LINES - used)
                for t in open_subs[:room]:
                    tg, tc = GLYPHS.get(t["status"], GLYPHS["pending"])
                    tt = trunc(t["title"], max(16, width - 8))
                    style = BOLD if t["status"] == "in_progress" else DIM
                    lines.append(f"    {tc}{tg}{RESET} {style}{tt}{RESET}")
                    used += 1
                if len(open_subs) > room and used < MAX_DETAIL_LINES:
                    lines.append(f"    {DIM}+{len(open_subs) - room} more tasks{RESET}")
                    used += 1

    if needs:
        lines.append(f"  {MAGENTA}{BOLD}? Needs you:{RESET} {trunc(needs, max(16, width - 16))}")
    if ysk:
        lines.append(f"  {CYAN}ⓘ You should know:{RESET} {DIM}{trunc(ysk, max(16, width - 22))}{RESET}")
    return lines


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    ws = payload.get("workspace") or {}
    cwd = Path(ws.get("current_dir") or payload.get("cwd") or os.getcwd())
    proj = Path(ws["project_dir"]) if ws.get("project_dir") else None
    task_file = find_task_file(cwd, proj)
    if not task_file:
        return 0
    try:
        rel = str(task_file.relative_to(cwd))
    except ValueError:
        rel = task_file.name
    if out := render(rel, parse_task_doc(task_file), int(payload.get("terminal_width") or 100), task_file):
        sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
