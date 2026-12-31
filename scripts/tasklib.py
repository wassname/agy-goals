"""Shared fast parser for hierarchical task.md (goal statement + goals -> sub-tasks),
live update_steps transcripts, and modern pi-goals.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

TASK_CANDIDATES = (
    "task.md",
    "tasks.md",
    "TASKS.md",
    ".agents/tasks.md",
    ".agents/task.md",
    ".agy/tasks.md",
    ".agy/task.md",
)

CHECKBOX_RE = re.compile(r"^([ \t]*)[-*]\s+\[([ xX/~*>!\?-])\]\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
GENERIC_HEADINGS = {"task", "tasks", "goal", "goals", "todo", "todos"}
APPENDIX_HEADINGS = {"log", "appendix", "notes", "evidence", "changelog", "history"}
TAIL_SCAN_BYTES = 512 * 1024


def strip_md_inline(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return " ".join(text.split())


def indent_width(prefix: str) -> int:
    return len(prefix.replace("\t", "  "))


def status_from_mark(mark: str) -> str:
    if mark in ("x", "X"):
        return "done"
    if mark in ("/", "~", "*", ">"):
        return "in_progress"
    if mark in ("!", "?"):
        return "blocked"
    if mark == "-":
        return "skipped"
    return "pending"


def walk_up_dirs(start: Path, stop: Path | None = None) -> list[Path]:
    dirs: list[Path] = []
    try:
        cur = start.resolve()
    except OSError:
        return dirs
    stop_res = stop.resolve() if stop else None
    for _ in range(12):
        dirs.append(cur)
        if (cur / ".git").exists() or (stop_res and cur == stop_res):
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    return dirs


def find_task_file(cwd: Path, project_dir: Path | None = None) -> Path | None:
    for d in walk_up_dirs(cwd, project_dir):
        for rel in TASK_CANDIDATES:
            p = d / rel
            if p.is_file():
                return p
    return None


def parse_task_doc(path: Path) -> dict:
    """Parse task.md into {goal_statement, goals: [{status, title, line, tasks: [...]}], flat: [...]}.

    - Text/blockquote before the first checklist item becomes the compact goal statement.
    - First-level checkboxes (minimum indent) are user goals.
    - Indented checkboxes beneath a goal are sub-tasks.
    """
    result: dict = {"goal_statement": "", "goals": [], "flat": []}
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return result

    in_fence = False
    in_frontmatter = False
    preamble_heading = ""
    preamble_lines: list[str] = []
    raw_items: list[tuple[int, dict]] = []

    for idx, line in enumerate(lines, start=1):
        if idx == 1 and line.strip() == "---":
            in_frontmatter = True
            continue
        if in_frontmatter:
            if line.strip() == "---":
                in_frontmatter = False
            continue

        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        stripped = line.strip()
        # Stop checklist parsing at a Log / Appendix section so notes never pollute the widget.
        if stripped.startswith("#"):
            h_text = strip_md_inline(stripped.lstrip("#").strip()).lower()
            if h_text in APPENDIX_HEADINGS:
                break

        m = CHECKBOX_RE.match(line)
        if m:
            ind = indent_width(m.group(1))
            item = {
                "status": status_from_mark(m.group(2)),
                "title": strip_md_inline(m.group(3)),
                "line": str(idx),
            }
            raw_items.append((ind, item))
            continue

        # Capture goal statement from preamble (before the first checklist item)
        if not raw_items:
            s = line.strip()
            if not s or s.startswith("<!--"):
                continue
            if s.startswith("#"):
                h = strip_md_inline(s.lstrip("#").strip())
                if h.lower() not in GENERIC_HEADINGS and not preamble_heading:
                    preamble_heading = h
            else:
                cleaned = strip_md_inline(s.lstrip(">").strip())
                if cleaned:
                    preamble_lines.append(cleaned)

    if preamble_lines:
        result["goal_statement"] = " ".join(preamble_lines[:2])
    elif preamble_heading:
        result["goal_statement"] = preamble_heading

    if not raw_items:
        return result

    base_indent = min(ind for ind, _ in raw_items)
    goals: list[dict] = []
    for ind, item in raw_items:
        result["flat"].append(item)
        if ind == base_indent or not goals:
            node = dict(item)
            node["tasks"] = []
            goals.append(node)
        else:
            goals[-1]["tasks"].append(item)

    result["goals"] = goals
    return result


def parse_md_tasks(path: Path) -> list[dict[str, str]]:
    """Backward-compatible flat list of all checkboxes."""
    return parse_task_doc(path)["flat"]


def resolve_transcript_path(transcript_path: str, conversation_id: str = "") -> Path | None:
    """Resolve transcript.jsonl, working around agy CLI passing antigravity/ instead of antigravity-cli/."""
    candidates: list[Path] = []
    if transcript_path:
        p = Path(transcript_path)
        candidates.append(p)
        if "/.gemini/antigravity/" in transcript_path:
            candidates.append(
                Path(
                    transcript_path.replace(
                        "/.gemini/antigravity/", "/.gemini/antigravity-cli/", 1
                    )
                )
            )
    if conversation_id:
        candidates.append(
            Path.home()
            / ".gemini"
            / "antigravity-cli"
            / "brain"
            / conversation_id
            / ".system_generated"
            / "logs"
            / "transcript.jsonl"
        )
    for c in candidates:
        if c.is_file():
            return c
    return None


def parse_latest_update_steps(
    transcript_path: str, conversation_id: str = ""
) -> tuple[list[dict[str, str]], int]:
    """Return (steps, lines_since_update) for the latest update_steps call."""
    p = resolve_transcript_path(transcript_path, conversation_id)
    if not p:
        return [], 0
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > TAIL_SCAN_BYTES:
                fh.seek(size - TAIL_SCAN_BYTES)
                fh.readline()
            chunk = fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return [], 0

    lines = chunk.splitlines()
    for offset, line in enumerate(reversed(lines)):
        if "update_steps" not in line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        for tc in reversed(entry.get("tool_calls") or []):
            if tc.get("name") != "update_steps":
                continue
            raw_steps = (tc.get("args") or {}).get("steps")
            if isinstance(raw_steps, str):
                try:
                    raw_steps = json.loads(raw_steps)
                except json.JSONDecodeError:
                    continue
            if isinstance(raw_steps, list):
                out: list[dict[str, str]] = []
                for s in raw_steps:
                    if isinstance(s, dict) and s.get("title"):
                        out.append(
                            {
                                "status": str(s.get("status", "pending")),
                                "title": strip_md_inline(str(s["title"])),
                            }
                        )
                return out, offset
    return [], 0


def sync_steps_to_tasks_md(steps: list[dict[str, str]], conversation_id: str) -> Path | None:
    """Mirror live update_steps to ~/.gemini/antigravity-cli/brain/<conv_id>/tasks.md so it's clickable."""
    if not conversation_id or not steps:
        return None
    brain_dir = Path.home() / ".gemini" / "antigravity-cli" / "brain" / conversation_id
    if not brain_dir.is_dir():
        return None
    out_path = brain_dir / "tasks.md"
    mark_map = {
        "done": "x",
        "in_progress": "/",
        "failed": "!",
        "blocked": "!",
        "skipped": "-",
        "pending": " ",
    }
    lines = ["# Tasks", ""]
    for s in steps:
        mark = mark_map.get(s.get("status", "pending"), " ")
        lines.append(f"- [{mark}] {s.get('title', '')}")
    content = "\n".join(lines) + "\n"
    try:
        if out_path.is_file() and out_path.read_text(encoding="utf-8", errors="ignore") == content:
            return out_path
        out_path.write_text(content, encoding="utf-8")
        return out_path
    except OSError:
        return None


def parse_modern_pi_goal(cwd: Path, project_dir: Path | None = None) -> dict[str, str] | None:
    """Return active modern pi-goals summary (ignores legacy v0.4 files)."""
    for d in walk_up_dirs(cwd, project_dir):
        goals_dir = d / ".pi" / "goals"
        if not goals_dir.is_dir():
            continue
        md_files = sorted(
            goals_dir.glob("*.md"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for gfile in md_files[:3]:
            try:
                text = gfile.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            lines = text.splitlines()
            has_goal = any(ln.strip() == "## Goal" for ln in lines)
            has_resume = any(
                ln.strip() in ("## Slop: Resume here", "## Resume here") for ln in lines
            )
            if not (has_goal and has_resume):
                continue
            title = gfile.stem
            now_line = ""
            needs_line = ""
            for raw in lines:
                s = raw.strip()
                if s.startswith("# ") and title == gfile.stem:
                    title = s[2:].strip()
                elif s.lower().startswith("needs you:"):
                    needs_line = s.split(":", 1)[1].strip()
                elif s.lower().startswith("now:"):
                    now_line = s.split(":", 1)[1].strip()
            return {"title": title, "needs": needs_line, "now": now_line}
    return None
