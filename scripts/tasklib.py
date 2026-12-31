"""Shared stdlib parser for goals.md / task.md and task-verifier transcript checks."""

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
)

TASK_BASENAMES = {"goals.md", "goal.md", "task.md", "tasks.md", "TASKS.md"}
CHECKBOX_RE = re.compile(r"^([ \t]*)[-*]\s+\[([ xX/~*>!\?-])\]\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
GENERIC_HEADINGS = {"task", "tasks", "goal", "goals", "todo", "todos"}
APPENDIX_HEADINGS = {"log", "appendix", "notes", "evidence", "changelog", "history"}
NEEDS_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?needs\s+you(?:\*\*)?\s*:\s*(.+?)\s*$", re.I)
YSK_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?you\s+should\s+know(?:\*\*)?\s*:\s*(.+?)\s*$", re.I)
VERDICT_PASS_RE = re.compile(r"(?:^|\n|content=)\s*(?:\*\*)?VERDICT\s*:\s*PASS(?:\*\*)?\b", re.I)
CONV_ID_RE = re.compile(r'"conversationId"\s*:\s*"([a-f0-9-]+)"', re.I)
SENDER_RE = re.compile(r"sender=([a-f0-9-]+)", re.I)
TAIL_SCAN_BYTES = 1024 * 1024


def strip_md(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return " ".join(text.split())


def status_from_mark(mark: str) -> str:
    if mark in ("x", "X"):
        return "done"
    if mark in ("/", "~", "*", ">"):
        return "in_progress"
    if mark in ("!", "?"):
        return "blocked"
    return "skipped" if mark == "-" else "pending"


def find_task_file(cwd: Path, project_dir: Path | None = None) -> Path | None:
    try:
        cur = cwd.resolve()
    except OSError:
        return None
    stop = project_dir.resolve() if project_dir else None
    for _ in range(12):
        for rel in TASK_CANDIDATES:
            p = cur / rel
            if p.is_file():
                return p
        if (cur / ".git").exists() or (stop and cur == stop) or cur.parent == cur:
            break
        cur = cur.parent
    return None


def is_task_file_path(path: Path) -> bool:
    return path.name in TASK_BASENAMES


def parse_task_text(text: str) -> dict:
    """Parse markdown into {goal_statement, goals, flat, needs_you, you_should_know}."""
    res: dict = {"goal_statement": "", "goals": [], "flat": [], "needs_you": "", "you_should_know": ""}
    in_fence = in_fm = in_appendix = False
    preamble_heading = ""
    preamble_lines: list[str] = []
    raw_items: list[tuple[int, dict]] = []

    for idx, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if idx == 1 and s == "---":
            in_fm = True
            continue
        if in_fm:
            if s == "---":
                in_fm = False
            continue
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if m := NEEDS_RE.match(line):
            res["needs_you"] = strip_md(m.group(1))
            continue
        if m := YSK_RE.match(line):
            res["you_should_know"] = strip_md(m.group(1))
            continue

        if s.startswith("#"):
            h = strip_md(s.lstrip("#").strip())
            if h.lower() in APPENDIX_HEADINGS:
                in_appendix = True
            elif not in_appendix and not raw_items and h.lower() not in GENERIC_HEADINGS and not preamble_heading:
                preamble_heading = h
            continue
        if in_appendix:
            continue

        if m := CHECKBOX_RE.match(line):
            ind = len(m.group(1).replace("\t", "  "))
            raw_items.append((ind, {"status": status_from_mark(m.group(2)), "title": strip_md(m.group(3))}))
        elif not raw_items and s and not s.startswith("<!--"):
            if cleaned := strip_md(s.lstrip(">").strip()):
                preamble_lines.append(cleaned)

    res["goal_statement"] = " ".join(preamble_lines[:2]) if preamble_lines else preamble_heading
    if not raw_items:
        return res

    base = min(ind for ind, _ in raw_items)
    for ind, item in raw_items:
        res["flat"].append(item)
        if ind == base or not res["goals"]:
            res["goals"].append(dict(item, tasks=[]))
        else:
            res["goals"][-1]["tasks"].append(item)
    return res


def parse_task_doc(path: Path) -> dict:
    try:
        return parse_task_text(path.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return parse_task_text("")


def resolve_transcript_path(transcript_path: str, conversation_id: str = "") -> Path | None:
    """Resolve transcript.jsonl, handling agy CLI passing antigravity/ instead of antigravity-cli/."""
    candidates: list[Path] = []
    if transcript_path:
        candidates.append(Path(transcript_path))
        if "/.gemini/antigravity/" in transcript_path:
            candidates.append(Path(transcript_path.replace("/.gemini/antigravity/", "/.gemini/antigravity-cli/", 1)))
    if conversation_id:
        candidates.append(Path.home() / ".gemini/antigravity-cli/brain" / conversation_id / ".system_generated/logs/transcript.jsonl")
    return next((c for c in candidates if c.is_file()), None)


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


def find_recent_verifier_pass(transcript_path: str, conversation_id: str = "") -> tuple[bool, str]:
    """Verify a real SYSTEM_MESSAGE from a task-verifier subagent returned VERDICT: PASS
    after the most recent non-goal file edit."""
    p = resolve_transcript_path(transcript_path, conversation_id)
    if not p:
        return False, "transcript.jsonl not found"
    try:
        with p.open("rb") as fh:
            size = p.stat().st_size
            if size > TAIL_SCAN_BYTES:
                fh.seek(size - TAIL_SCAN_BYTES)
                fh.readline()
            chunk = fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return False, "could not read transcript.jsonl"

    verifier_ids: set[str] = set()
    awaiting_id = False
    last_pass = last_code_edit = -1

    for idx, line in enumerate(chunk.splitlines()):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        etype, source = entry.get("type") or "", entry.get("source") or ""

        if etype == "PLANNER_RESPONSE":
            for tc in entry.get("tool_calls") or []:
                name, args = tc.get("name") or "", tc.get("args") or {}
                if name == "invoke_subagent" and _unquote(args.get("TypeName")) == "task-verifier":
                    awaiting_id = True
                elif name in ("edit_file", "write_file"):
                    fpath = _unquote(args.get("Path"))
                    if fpath and not is_task_file_path(Path(fpath)):
                        last_code_edit = idx
        elif etype == "GENERIC" and awaiting_id:
            if m := CONV_ID_RE.search(str(entry.get("content") or "")):
                verifier_ids.add(m.group(1))
                awaiting_id = False
        elif etype == "SYSTEM_MESSAGE" and source == "SYSTEM" and verifier_ids:
            content = str(entry.get("content") or "")
            m_sender = SENDER_RE.search(content)
            if m_sender and m_sender.group(1) in verifier_ids and VERDICT_PASS_RE.search(content):
                last_pass = idx

    if last_pass < 0:
        return False, "no task-verifier VERDICT: PASS found in transcript"
    if last_code_edit > last_pass:
        return False, "workspace files changed after last task-verifier PASS; re-run task-verifier"
    return True, "verified"
