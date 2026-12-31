"""Shared fast parser for hierarchical task.md / goals.md (goal statement + level-1 user goals
-> indented tasks + Log/Appendix + Needs you / You should know callouts) and transcript verification.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

TASK_CANDIDATES = (
    "goals.md",
    "goal.md",
    "task.md",
    "tasks.md",
    "TASKS.md",
    ".agents/goals.md",
    ".agents/tasks.md",
    ".agents/task.md",
    ".agy/goals.md",
    ".agy/tasks.md",
    ".agy/task.md",
)

CHECKBOX_RE = re.compile(r"^([ \t]*)[-*]\s+\[([ xX/~*>!\?-])\]\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
GENERIC_HEADINGS = {"task", "tasks", "goal", "goals", "todo", "todos"}
APPENDIX_HEADINGS = {"log", "appendix", "notes", "evidence", "changelog", "history"}
CALLOUT_NEEDS_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?needs\s+you(?:\*\*)?\s*:\s*(.+?)\s*$", re.IGNORECASE)
CALLOUT_YSK_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?you\s+should\s+know(?:\*\*)?\s*:\s*(.+?)\s*$", re.IGNORECASE)
TAIL_SCAN_BYTES = 1024 * 1024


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


def is_task_file_path(path: Path) -> bool:
    name = path.name
    parent = path.parent.name
    if name in ("goals.md", "goal.md", "task.md", "tasks.md", "TASKS.md"):
        if parent in (".agents", ".agy"):
            return True
        return True
    return False


def parse_task_text(text: str) -> dict:
    """Parse markdown text into {goal_statement, goals, flat, needs_you, you_should_know}."""
    result: dict = {
        "goal_statement": "",
        "goals": [],
        "flat": [],
        "needs_you": "",
        "you_should_know": "",
    }
    lines = text.splitlines()

    in_fence = False
    in_frontmatter = False
    in_appendix = False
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

        # Capture latest Needs you / You should know callouts anywhere (including Log)
        m_needs = CALLOUT_NEEDS_RE.match(line)
        if m_needs:
            result["needs_you"] = strip_md_inline(m_needs.group(1))
            continue
        m_ysk = CALLOUT_YSK_RE.match(line)
        if m_ysk:
            result["you_should_know"] = strip_md_inline(m_ysk.group(1))
            continue

        stripped = line.strip()
        if stripped.startswith("#"):
            h_text = strip_md_inline(stripped.lstrip("#").strip())
            if h_text.lower() in APPENDIX_HEADINGS:
                in_appendix = True
                continue
            if not in_appendix and not raw_items:
                if h_text.lower() not in GENERIC_HEADINGS and not preamble_heading:
                    preamble_heading = h_text
            continue

        if in_appendix:
            continue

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

        if not raw_items:
            if not stripped or stripped.startswith("<!--"):
                continue
            cleaned = strip_md_inline(stripped.lstrip(">").strip())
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


def parse_task_doc(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {
            "goal_statement": "",
            "goals": [],
            "flat": [],
            "needs_you": "",
            "you_should_know": "",
        }
    return parse_task_text(text)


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


def _unquote(val: object) -> str:
    if not isinstance(val, str):
        return ""
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            decoded = json.loads(s)
            if isinstance(decoded, str):
                return decoded
        except json.JSONDecodeError:
            pass
    return s


VERDICT_PASS_RE = re.compile(
    r"(?:^|\n|content=)\s*(?:\*\*)?VERDICT\s*:\s*PASS(?:\*\*)?\b", re.IGNORECASE
)
CITED_CHECK_RE = re.compile(r'[-*]\s+`?[\w./-]+\.[a-zA-Z0-9]+`?\s*:.*["\']|[-*]\s+`?(?:git\s+diff|git\s+status|pytest|python|unittest)', re.IGNORECASE)
CONV_ID_RE = re.compile(r'"conversationId"\s*:\s*"([a-f0-9-]+)"', re.IGNORECASE)
SENDER_RE = re.compile(r"sender=([a-f0-9-]+)", re.IGNORECASE)


def find_recent_verifier_pass(
    transcript_path: str,
    conversation_id: str = "",
    goal_title: str = "",
) -> tuple[bool, str]:
    """Check transcript.jsonl for a real SYSTEM_MESSAGE from a task-verifier subagent
    returning VERDICT: PASS with at least one cited file/diff check after the last edit to task/goals.
    """
    p = resolve_transcript_path(transcript_path, conversation_id)
    if not p:
        return False, "transcript.jsonl not found"
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            if size > TAIL_SCAN_BYTES:
                fh.seek(size - TAIL_SCAN_BYTES)
                fh.readline()
            chunk = fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return False, "could not read transcript.jsonl"

    verifier_ids: set[str] = set()
    awaiting_verifier_id = False
    last_pass_step = -1
    last_pass_detail = ""
    last_non_task_edit_step = -1

    for idx, line in enumerate(chunk.splitlines()):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        etype = entry.get("type") or ""
        source = entry.get("source") or ""

        if etype == "PLANNER_RESPONSE":
            for tc in entry.get("tool_calls") or []:
                name = tc.get("name") or ""
                args = tc.get("args") or {}
                if name == "invoke_subagent":
                    tname = _unquote(args.get("TypeName"))
                    if tname == "task-verifier":
                        awaiting_verifier_id = True
                elif name in ("edit_file", "write_file"):
                    fpath = _unquote(args.get("Path"))
                    if fpath and not is_task_file_path(Path(fpath)):
                        last_non_task_edit_step = idx

        elif etype == "GENERIC" and awaiting_verifier_id:
            content = str(entry.get("content") or "")
            m_cid = CONV_ID_RE.search(content)
            if m_cid:
                verifier_ids.add(m_cid.group(1))
                awaiting_verifier_id = False

        elif etype == "SYSTEM_MESSAGE" and source == "SYSTEM" and verifier_ids:
            content = str(entry.get("content") or "")
            m_sender = SENDER_RE.search(content)
            if not m_sender or m_sender.group(1) not in verifier_ids:
                continue
            if VERDICT_PASS_RE.search(content) and CITED_CHECK_RE.search(content):
                # Optional match: if multiple goals exist, accept if goal words appear or latest pass is fresh
                last_pass_step = idx
                last_pass_detail = f"verified by task-verifier ({m_sender.group(1)[:8]})"

    if last_pass_step < 0:
        return False, "no task-verifier VERDICT: PASS with cited file/diff checks found in transcript"
    if last_non_task_edit_step > last_pass_step:
        return False, "workspace files were edited after the last task-verifier PASS; re-run task-verifier"
    return True, last_pass_detail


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
            ysk_line = ""
            for raw in lines:
                s = raw.strip()
                if s.startswith("# ") and title == gfile.stem:
                    title = s[2:].strip()
                elif s.lower().startswith("needs you:"):
                    needs_line = s.split(":", 1)[1].strip()
                elif s.lower().startswith("you should know:"):
                    ysk_line = s.split(":", 1)[1].strip()
                elif s.lower().startswith("now:"):
                    now_line = s.split(":", 1)[1].strip()
            return {"title": title, "needs": needs_line, "ysk": ysk_line, "now": now_line}
    return None
