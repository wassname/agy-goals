#!/usr/bin/env python3
"""agy-goals: single-file runtime for Antigravity CLI statusLine, hooks, and setup.

Subcommands:
  statusline   Render <=5-line clickable monochrome widget for goals.md / task.md
  hook         Handle SessionStart, PreInvocation, PreToolUse, PostToolUse, and Stop hooks
  enable       Wire statusLine into ~/.gemini/antigravity-cli/settings.json (--disable to revert)
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

TASK_CANDIDATES = (
    "goals.md", "goal.md", "task.md", "tasks.md", "TASKS.md",
    ".agents/goals.md", ".agents/tasks.md", ".agents/task.md",
)
TASK_BASENAMES = {"goals.md", "goal.md", "task.md", "tasks.md", "TASKS.md"}
SESSION_GOAL_RE = re.compile(r"^([a-f0-9]{6,})-v(\d+)\.md$", re.I)
UUID_IN_PATH_RE = re.compile(r"/brain/([a-f0-9-]{8,})/", re.I)
GENERIC_H = {"task", "tasks", "goal", "goals", "todo", "todos"}
APPENDIX_H = {
    "log", "appendix", "notes", "evidence", "changelog", "history",
    "result mock-up", "result mockup", "judging", "concepts", "jargon", "resume here",
}

CHECKBOX_RE = re.compile(r"^([ \t]*)(?:[-*]|\d+[.)])\s+\[([ xX/~*>!\?-]?)\]\s+(.+?)\s*$")
LEAD_NUM_RE = re.compile(r"^(?:#?\d+[.):]?)\s+")
SLOP_RE = re.compile(r"^slop\s*:\s*", re.I)
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
PAUSED_RE = re.compile(r"<!--\s*paused\s*-->", re.I)
CLOSED_RE = re.compile(r"<!--\s*closed\s*-->", re.I)
NEEDS_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?needs\s+you(?:\*\*)?\s*:\s*(.+?)\s*$", re.I)
YSK_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?you\s+should\s+know(?:\*\*)?\s*:\s*(.+?)\s*$", re.I)
NOW_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?now(?:\*\*)?\s*:\s*(.+?)\s*$", re.I)
VERDICT_PASS_RE = re.compile(r"(?:^|\n|content=)\s*(?:\*\*)?VERDICT\s*:\s*PASS(?:\*\*)?\b", re.I)
VERDICT_YSK_RE = re.compile(r"(?:^|\n|content=)\s*(?:[-*]\s+)?(?:\*\*)?YOU\s+SHOULD\s+KNOW(?:\*\*)?\s*:\s*(.+)", re.I)
CONV_ID_RE = re.compile(r'"conversationId"\s*:\s*"([a-f0-9-]+)"', re.I)
SENDER_RE = re.compile(r"sender=([a-f0-9-]+)", re.I)
EMPTY_YSK_TOKENS = {"", "none", "na", "nil", "omit", "nothing"}

RESET, DIM, BOLD = "\033[0m", "\033[2m", "\033[1m"
GLYPHS = {"done": ("✓", DIM), "in_progress": ("▸", BOLD), "blocked": ("!", BOLD), "failed": ("!", BOLD), "skipped": ("–", DIM), "pending": ("◻", DIM)}
MARKS = {"in_progress": "[/]", "blocked": "[!]", "pending": "[ ]", "done": "[x]", "skipped": "[-]"}
MAX_TOTAL_LINES, MAX_SUBTASKS, MAX_TICKS, REMIND_STEPS = 5, 2, 16, 12


# --- Parsing ---

def strip_md(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return " ".join(re.sub(r"`([^`]+)`", r"\1", s).split())


def status_of(mark: str) -> str:
    if mark in ("x", "X"):
        return "done"
    if mark in ("/", "~", "*", ">"):
        return "in_progress"
    if mark in ("!", "?"):
        return "blocked"
    return "skipped" if mark == "-" else "pending"


def is_goal_file(path: Path) -> bool:
    return path.name in TASK_BASENAMES or (path.parent.name == "goals" and bool(SESSION_GOAL_RE.match(path.name)))


def extract_conv_id(payload: dict) -> str:
    for key in ("conversationId", "conversation_id", "session_id"):
        if isinstance(v := payload.get(key), str) and v.strip():
            return v.strip()
    for key in ("transcriptPath", "transcript_path", "artifactDirectoryPath"):
        if isinstance(v := payload.get(key), str) and (m := UUID_IN_PATH_RE.search(v)):
            return m.group(1)
    return ""


def _session_tokens(conv_id: str) -> set[str]:
    clean = re.sub(r"[^a-f0-9]", "", conv_id.lower())
    if len(clean) < 6:
        return {clean} if clean else set()
    return {clean[-6:], clean[:6], conv_id.lower()}


def _is_closed_file(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return bool(CLOSED_RE.search(fh.read(128 * 1024).decode("utf-8", errors="ignore")))
    except OSError:
        return False


def find_task_file(cwd: Path, stop: Path | None = None, conv_id: str = "") -> Path | None:
    try:
        start = cwd.resolve()
    except OSError:
        return None
    stop_res = stop.resolve() if stop else None
    chain, cur, anchored = [], start, False
    for _ in range(12):
        chain.append(cur)
        if (cur / ".git").exists() or (stop_res and cur == stop_res):
            anchored = True
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    dirs = chain if anchored else [start]

    if tokens := _session_tokens(conv_id):
        for d in dirs:
            gdir = d / ".agents/goals"
            if not gdir.is_dir():
                continue
            matches: list[tuple[int, Path]] = []
            try:
                for p in gdir.iterdir():
                    if p.is_file() and (m := SESSION_GOAL_RE.match(p.name)) and m.group(1).lower() in tokens:
                        matches.append((int(m.group(2)), p))
            except OSError:
                continue
            if matches:
                _, latest = max(matches, key=lambda x: x[0])
                return None if _is_closed_file(latest) else latest

    for d in dirs:
        for rel in TASK_CANDIDATES:
            if (p := d / rel).is_file():
                return None if _is_closed_file(p) else p
    return None


def parse_text(text: str) -> dict:
    doc: dict = {
        "goal_statement": "", "goals": [], "flat": [],
        "needs_you": "", "you_should_know": "", "all_ysk": set(), "now": "",
        "paused": bool(PAUSED_RE.search(text)),
        "closed": bool(CLOSED_RE.search(text)),
        "result_mockup": "", "result_mockup_approved": False, "trap": "",
    }
    in_fence = in_fm = in_app = preamble_done = False
    cur_sec = ""
    heading, preamble, raw = "", [], []
    mockup_lines: list[str] = []
    trap_lines: list[str] = []

    for idx, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if idx == 1 and s == "---":
            in_fm = True
            continue
        if in_fm:
            in_fm = s != "---"
            continue
        if FENCE_RE.match(line):
            in_fence = not in_fence
            if cur_sec == "mockup":
                mockup_lines.append(line)
            continue
        if in_fence:
            if cur_sec == "mockup":
                mockup_lines.append(line)
            continue
        if m := NEEDS_RE.match(line):
            doc["needs_you"] = strip_md(m.group(1))
            continue
        if m := YSK_RE.match(line):
            ysk_val = strip_md(m.group(1))
            doc["you_should_know"] = ysk_val
            if ysk_val:
                doc["all_ysk"].add(ysk_val)
            continue
        if m := NOW_RE.match(line):
            doc["now"] = strip_md(m.group(1))
            continue
        if s.startswith("#"):
            raw_h = strip_md(s.lstrip("#").strip())
            is_slop = bool(SLOP_RE.match(raw_h))
            bare_h = SLOP_RE.sub("", raw_h).lower()
            cur_sec = ""
            if bare_h in ("result mock-up", "result mockup"):
                in_app, cur_sec = True, "mockup"
                doc["result_mockup_approved"] = not is_slop
                if preamble:
                    preamble_done = True
            elif bare_h.startswith("could look done") or bare_h == "judging":
                in_app, cur_sec = True, "trap"
                if preamble:
                    preamble_done = True
            elif bare_h in APPENDIX_H or is_slop:
                in_app = True
                if preamble:
                    preamble_done = True
            elif bare_h in GENERIC_H:
                in_app = False
                if preamble:
                    preamble_done = True
            elif not in_app and not raw and not heading:
                heading = raw_h
            continue

        if cur_sec == "mockup":
            mockup_lines.append(line)
            continue
        if cur_sec == "trap":
            if s:
                trap_lines.append(s)
            continue
        if in_app:
            continue
        if m := CHECKBOX_RE.match(line):
            raw.append((len(m.group(1).replace("\t", "  ")), {"status": status_of(m.group(2)), "title": strip_md(m.group(3))}))
        elif not raw and not preamble_done:
            if not s:
                if preamble:
                    preamble_done = True
            elif not s.startswith("<!--"):
                if cleaned := strip_md(s.lstrip(">").strip()):
                    preamble.append(cleaned)

    doc["goal_statement"] = " ".join(preamble[:2]) if preamble else heading
    doc["result_mockup"] = "\n".join(mockup_lines).strip()
    doc["trap"] = "\n".join(trap_lines).strip()
    if raw:
        base = min(ind for ind, _ in raw)
        for ind, item in raw:
            doc["flat"].append(item)
            if ind == base or not doc["goals"]:
                doc["goals"].append(dict(item, num=len(doc["goals"]) + 1, tasks=[]))
            else:
                doc["goals"][-1]["tasks"].append(item)
    return doc


def parse_file(path: Path) -> dict:
    try:
        with path.open("rb") as fh:
            raw = fh.read(128 * 1024)
        text = raw.decode("utf-8", errors="ignore")
    except OSError:
        return parse_text("")
    doc = parse_text(text)
    doc["nonempty"] = bool(text.strip())
    return doc


# --- StatusLine widget ---

def trunc(s: str, w: int) -> str:
    return s if w <= 4 or len(s) <= w else s[: max(1, w - 1)] + "…"


def osc8(path: Path, label: str) -> str:
    return f"\033]8;;file://{quote(str(path.resolve()), safe='/:')}\033\\{label}\033]8;;\033\\"


def ticks(items: list[dict], cap: int = MAX_TICKS) -> str:
    bar = "".join(f"{GLYPHS[i['status']][1]}{GLYPHS[i['status']][0]}{RESET}" for i in items[:cap])
    return bar + (f"{DIM}+{len(items) - cap}{RESET}" if len(items) > cap else "")


def is_active(status: str) -> bool:
    return status in ("in_progress", "blocked", "failed")


def render_statusline(label: str, doc: dict, width: int, path: Path) -> list[str]:
    goals, stmt = doc["goals"], doc["goal_statement"]
    needs, ysk, now_txt, paused = doc["needs_you"], doc["you_should_know"], doc["now"], doc["paused"]
    safe_w = max(24, width - 4)
    title = osc8(path, f"{BOLD}{label}{RESET}") + (f" {DIM}(paused){RESET}" if paused else "")
    label_len = len(label) + (9 if paused else 0)

    if not (goals or stmt or needs or ysk or now_txt):
        if doc.get("nonempty"):
            return [f"{title}  {DIM}│ {trunc('no # Goal or - [ ] items parsed (click to open)', max(12, safe_w - label_len - 5))}{RESET}"]
        return []

    callouts = ([f"  {BOLD}? Needs you:{RESET} {trunc(needs, max(12, safe_w - 15))}"] if needs else []) + (
        [f"  {DIM}i You should know: {trunc(ysk, max(12, safe_w - 21))}{RESET}"] if ysk else []
    )
    now_line = f"  {DIM}→ Now:{RESET} {trunc(now_txt, max(12, safe_w - 10))}" if now_txt else ""

    if not goals:
        hdr = f"{title}  {DIM}│{RESET} {trunc(stmt, max(12, safe_w - label_len - 5))}" if stmt else title
        mid = [now_line] if now_line else []
        return ([hdr] + mid + callouts)[:MAX_TOTAL_LINES]

    done = sum(1 for g in goals if g["status"] == "done")
    active = [g for g in goals if is_active(g["status"]) or (g["status"] == "pending" and any(is_active(t["status"]) for t in g["tasks"]))]
    pending = [g for g in goals if g["status"] == "pending" and g not in active]
    overflow_len = len(f"+{len(goals) - MAX_TICKS}") if len(goals) > MAX_TICKS else 0
    prefix_len = label_len + 4 + min(len(goals), MAX_TICKS) + overflow_len + len(f"{done}/{len(goals)}")
    hdr = f"{title}  {ticks(goals)}  {DIM}{done}/{len(goals)}{RESET}"
    if stmt and safe_w - prefix_len > 14:
        hdr += f"  {DIM}│{RESET} {trunc(stmt, safe_w - prefix_len - 5)}"

    ordered = active + pending
    footer = ([now_line] if now_line else []) + callouts
    budget = max(0, MAX_TOTAL_LINES - 1 - len(footer))
    if budget <= 1 or (budget <= 2 and len(ordered) >= 2 and (now_line or len(active) >= 2)):
        sub_cap = 0
    elif len(active) >= 2:
        sub_cap = 1
    else:
        sub_cap = MAX_SUBTASKS
    body_items: list[tuple[bool, str]] = []
    for idx, g in enumerate(ordered):
        if len(body_items) >= budget:
            break
        subs = g["tasks"]
        gg, gc = GLYPHS[g["status"]]
        sub_str, sub_len = "", 0
        if subs:
            sd = sum(1 for t in subs if t["status"] == "done")
            sub_ov = len(f"+{len(subs) - 10}") if len(subs) > 10 else 0
            sub_str = f"  {ticks(subs, 10)} {DIM}{sd}/{len(subs)}{RESET}"
            sub_len = 3 + min(len(subs), 10) + sub_ov + len(f"{sd}/{len(subs)}")
        num_prefix = f"{g['num']}. "
        gt = trunc(LEAD_NUM_RE.sub("", g["title"]), max(12, safe_w - 4 - len(num_prefix) - sub_len))
        body_items.append((True, f"  {gc}{gg}{RESET} {DIM}{num_prefix}{RESET}{BOLD + gt + RESET if g in active else gt}{sub_str}"))

        if subs and sub_cap > 0 and (g in active or (not active and idx == 0)):
            open_subs = [t for t in subs if is_active(t["status"])] + [t for t in subs if t["status"] == "pending"]
            reserve = 1 if (len(ordered) - idx - 1 > 0 and budget >= 3) else 0
            for t in open_subs[: min(sub_cap, max(0, budget - len(body_items) - reserve))]:
                tg, tc = GLYPHS[t["status"]]
                style = BOLD if t["status"] == "in_progress" else DIM
                body_items.append((False, f"    {tc}{tg}{RESET} {style}{trunc(t['title'], max(12, safe_w - 6))}{RESET}"))

    hidden = len(ordered) - sum(1 for is_g, _ in body_items if is_g)
    if hidden > 0 and budget >= 3:
        if len(body_items) >= budget:
            popped_is_g, _ = body_items.pop()
            if popped_is_g:
                hidden += 1
        body_items.append((False, f"  {DIM}+{hidden} more{RESET}"))

    return ([hdr] + [ln for _, ln in body_items] + footer)[:MAX_TOTAL_LINES]


def display_label(task_file: Path, cwd: Path) -> str:
    if task_file.parent.name == "goals" and SESSION_GOAL_RE.match(task_file.name):
        return task_file.name
    try:
        return str(task_file.relative_to(cwd))
    except ValueError:
        return task_file.name


def cmd_statusline() -> int:
    try:
        payload = json.load(sys.stdin)
        ws = payload.get("workspace") or {}
        cwd = Path(ws.get("current_dir") or payload.get("cwd") or os.getcwd())
        conv_id = extract_conv_id(payload)
        task_file = find_task_file(cwd, Path(ws["project_dir"]) if ws.get("project_dir") else None, conv_id=conv_id)
        if not task_file:
            return 0
        doc = parse_file(task_file)
        if doc["closed"]:
            return 0
        if out := render_statusline(display_label(task_file, cwd), doc, int(payload.get("terminal_width") or 100), task_file):
            sys.stdout.write("\n".join(out) + "\n")
    except Exception:
        return 0
    return 0


# --- Lifecycle hooks ---

def _unquote(v: object) -> str:
    if not isinstance(v, str):
        return ""
    s = v.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            if isinstance(d := json.loads(s), str):
                return d
        except json.JSONDecodeError:
            pass
    return s


def scan_transcript(transcript_path: str, conv_id: str) -> tuple[bool, int, int, bool, str]:
    cands = []
    if transcript_path:
        cands.append(Path(transcript_path))
        if "/.gemini/antigravity/" in transcript_path:
            cands.append(Path(transcript_path.replace("/.gemini/antigravity/", "/.gemini/antigravity-cli/", 1)))
    if conv_id:
        cands.append(Path.home() / ".gemini/antigravity-cli/brain" / conv_id / ".system_generated/logs/transcript.jsonl")
    p = next((c for c in cands if c.is_file()), None)
    if not p:
        return False, -1, -1, False, "transcript.jsonl not found"

    vids, awaiting, last_pass, last_edit, has_ysk = set(), 0, -1, -1, False
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as fh:
            for idx, line in enumerate(fh):
                if not (
                    "task-verifier" in line
                    or (awaiting > 0 and "conversationId" in line)
                    or "edit_file" in line
                    or "write_file" in line
                    or (vids and "SYSTEM_MESSAGE" in line)
                ):
                    continue
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                et, src = e.get("type") or "", e.get("source") or ""
                if et == "PLANNER_RESPONSE":
                    for tc in e.get("tool_calls") or []:
                        n, a = tc.get("name") or "", tc.get("args") or {}
                        if n == "invoke_subagent" and _unquote(a.get("TypeName")) == "task-verifier":
                            awaiting += 1
                        elif n in ("edit_file", "write_file") and (fp := _unquote(a.get("Path"))) and not is_goal_file(Path(fp)):
                            last_edit = idx
                elif et == "GENERIC" and awaiting > 0:
                    if m := CONV_ID_RE.search(str(e.get("content") or "")):
                        vids.add(m.group(1))
                        awaiting -= 1
                elif et == "SYSTEM_MESSAGE" and src == "SYSTEM" and vids:
                    c = str(e.get("content") or "")
                    if (ms := SENDER_RE.search(c)) and ms.group(1) in vids:
                        if VERDICT_PASS_RE.search(c):
                            last_pass = idx
                        if (my := VERDICT_YSK_RE.search(c)) and re.sub(r"[\s().,—-]+", "", my.group(1)).lower() not in EMPTY_YSK_TOKENS:
                            has_ysk = True
    except OSError:
        return False, -1, -1, False, "could not read transcript.jsonl"
    return True, last_pass, last_edit, has_ysk, ""


def _prior_version_has_ysk(path: Path, ysk: str) -> bool:
    m = SESSION_GOAL_RE.match(path.name)
    if not (m and path.parent.name == "goals" and path.parent.is_dir()):
        return False
    prefix, ver = m.group(1).lower(), int(m.group(2))
    try:
        for p in path.parent.iterdir():
            if (pm := SESSION_GOAL_RE.match(p.name)) and pm.group(1).lower() == prefix and int(pm.group(2)) < ver:
                if ysk in parse_file(p)["all_ysk"]:
                    return True
    except OSError:
        return False
    return False


def simulate_edit(tool: str, args: dict, before: str) -> str | None:
    if tool == "write_file" and isinstance(args.get("Content"), str):
        return before + args["Content"] if args.get("Append") else args["Content"]
    if tool == "edit_file":
        if isinstance(edits := args.get("Edits"), list) and edits:
            out = before
            for e in edits:
                if isinstance(e, dict) and isinstance(e.get("Target"), str) and isinstance(e.get("Replacement"), str):
                    out = out.replace(e["Target"], e["Replacement"])
            return out
        if isinstance(args.get("Target"), str) and isinstance(args.get("Replacement"), str) and args["Target"] in before:
            return before.replace(args["Target"], args["Replacement"])
    return None


def pre_tool_use(payload: dict) -> dict:
    tc = payload.get("toolCall") or {}
    tool, args = str(tc.get("name") or ""), tc.get("args") or {}
    if tool not in ("edit_file", "write_file") or not isinstance(raw := args.get("Path"), str):
        return {"decision": "allow"}
    path = Path(raw)
    if not is_goal_file(path):
        return {"decision": "allow"}
    existed = path.is_file()
    if existed:
        try:
            before_text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return {"decision": "allow"}
    else:
        before_text = ""
    if (after_text := simulate_edit(tool, args, before_text)) is None:
        return {"decision": "allow"}

    b, a = parse_text(before_text), parse_text(after_text)
    tr_path, conv_id = str(payload.get("transcriptPath") or ""), str(payload.get("conversationId") or "")
    scan_cache: tuple[bool, int, int, bool, str] | None = None

    def get_scan() -> tuple[bool, int, int, bool, str]:
        nonlocal scan_cache
        if scan_cache is None:
            scan_cache = scan_transcript(tr_path, conv_id)
        return scan_cache

    if existed:
        b_done = Counter(g["title"] for g in b["goals"] if g["status"] == "done")
        a_done = Counter(g["title"] for g in a["goals"] if g["status"] == "done")
        if newly_done := [t for t, c in a_done.items() if c > b_done[t]]:
            found, last_pass, last_edit, _, err = get_scan()
            if not found:
                why = err
            elif last_pass < 0:
                why = "no task-verifier VERDICT: PASS found in transcript"
            elif last_edit > last_pass:
                why = "workspace files changed after last task-verifier PASS; re-run task-verifier"
            else:
                why = ""
            if why:
                return {"decision": "deny", "reason": f"Cannot mark level-1 goal [x] ({'; '.join(newly_done[:2])}): {why}. Invoke read-only `task-verifier` to check git diff and cited files and return `VERDICT: PASS` first."}

        stmt_changed = bool(b["goal_statement"]) and b["goal_statement"] != a["goal_statement"]
        mockup_changed = bool(b["result_mockup"]) and b["result_mockup_approved"] and b["result_mockup"] != a["result_mockup"]
        b_all, a_all = Counter(g["title"] for g in b["goals"]), Counter(g["title"] for g in a["goals"])
        altered = [t for t, c in b_all.items() if a_all[t] < c]
        if stmt_changed or mockup_changed or altered:
            parts = (
                (["edits `# Goal`"] if stmt_changed else [])
                + (["edits approved `## Result mock-up`"] if mockup_changed else [])
                + ([f"rewrites/removes level-1 goal(s): {'; '.join(altered[:2])}"] if altered else [])
            )
            return {
                "decision": "deny",
                "reason": (
                    f"Cannot modify user-owned section(s) in `{path.name}` ({' and '.join(parts)}). "
                    "Write proposed revisions under a `## Slop:` heading, create the next version (`<last6>-v2.md`) after user approval, "
                    "or ask the user to edit the file directly."
                ),
            }

    if new_ysk := [y for y in a["all_ysk"] if y not in b["all_ysk"]]:
        found, _, _, has_ysk, _ = get_scan()
        if not (found and has_ysk) and not all(_prior_version_has_ysk(path, y) for y in new_ysk):
            return {
                "decision": "deny",
                "reason": (
                    f"Cannot write `You should know:` in `{path.name}` without a `task-verifier` `YOU SHOULD KNOW:` reply in the transcript. "
                    "Put live status in `Now:`, open user decisions in `Needs you:`, or routine notes in a dated `## Log` line."
                ),
            }
    return {"decision": "allow"}


def summarize(rel: str, doc: dict, include_mockup: bool = False, file_bytes: int = 0) -> str:
    goals, stmt = doc["goals"], doc["goal_statement"]
    done = sum(1 for g in goals if g["status"] == "done")
    tag = " (paused)" if doc["paused"] else ""
    lines = [f"Goal ({rel}{tag}, {done}/{len(goals)} done): {trunc(stmt, 200)}" if stmt else f"Active goals in `{rel}`{tag} ({done}/{len(goals)} done):"]
    for g in goals:
        if g["status"] not in ("done", "skipped") and len(lines) < 13:
            lines.append(f"- {MARKS[g['status']]} {g['num']}. {trunc(LEAD_NUM_RE.sub('', g['title']), 140)}")
            for t in g["tasks"]:
                if t["status"] not in ("done", "skipped") and len(lines) < 13:
                    lines.append(f"  - {MARKS[t['status']]} {trunc(t['title'], 140)}")
    if doc["trap"]:
        trap_lines = [trunc(ln, 160) for ln in doc["trap"].splitlines()[:4]]
        lines.append("Could look done without being done:\n" + "\n".join(trap_lines))
    if include_mockup and doc["result_mockup"]:
        m_lines = doc["result_mockup"].splitlines()[:12]
        lines.append("Result mock-up:\n" + "\n".join(m_lines) + ("\n..." if len(doc["result_mockup"].splitlines()) > 12 else ""))
    if doc["now"]:
        lines.append(f"Now: {trunc(doc['now'], 180)}")
    if doc["needs_you"]:
        lines.append(f"Needs you: {trunc(doc['needs_you'], 180)}")
    if doc["you_should_know"]:
        lines.append(f"You should know: {trunc(doc['you_should_know'], 180)}")
    if file_bytes > 10_000:
        lines.append(f"Note: `{rel}` is {file_bytes // 1024} KB — keep `## Log` to 1-line dated pointers (put detailed reports in a journal/report file) and clear resolved `You should know:` / `Needs you:` lines.")
    return "\n".join(lines)


def emit(obj: dict) -> int:
    sys.stdout.write(json.dumps(obj) + "\n")
    return 0


def cmd_hook() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return emit({})
    ev = payload.get("hookEventName") or ""
    if ev == "PreToolUse":
        return emit(pre_tool_use(payload))
    if ev == "PostToolUse":
        tc = payload.get("toolCall") or {}
        raw_p = (tc.get("args") or {}).get("Path")
        art = payload.get("artifactDirectoryPath")
        if isinstance(raw_p, str) and is_goal_file(Path(raw_p)) and Path(raw_p).is_file() and art:
            sf = Path(art) / "scratch/.agy_goals_hook_state.json"
            cid = extract_conv_id(payload) or "default"
            try:
                st = json.loads(sf.read_text(encoding="utf-8")) if sf.is_file() else {}
                prev = st.get(cid) or {}
                step_idx = int(payload.get("stepIdx") or prev.get("step_idx") or 0)
                st[cid] = {"path": str(Path(raw_p).resolve()), "mtime_ns": Path(raw_p).stat().st_mtime_ns, "step_idx": step_idx}
                sf.parent.mkdir(parents=True, exist_ok=True)
                sf.write_text(json.dumps(st), encoding="utf-8")
            except Exception:
                pass
        return emit({})

    ws = payload.get("workspacePaths") or []
    cwd_str = payload.get("cwd") or (ws[0] if ws else "")
    if not cwd_str:
        return emit({})
    cwd = Path(cwd_str)
    conv_id = extract_conv_id(payload)
    tf = find_task_file(cwd, Path(ws[0]) if ws else None, conv_id=conv_id)
    if not tf:
        return emit({})
    doc = parse_file(tf)
    if doc["closed"] or (not doc["flat"] and not doc["goal_statement"] and not doc["now"]):
        return emit({})
    try:
        rel = str(tf.relative_to(cwd))
    except ValueError:
        rel = tf.name

    in_prog = [i for i in doc["flat"] if i["status"] == "in_progress"]
    has_open = any(i["status"] in ("in_progress", "blocked", "pending") for i in doc["flat"]) or ((doc["goal_statement"] or doc["now"]) and not doc["flat"])
    sf = Path(payload["artifactDirectoryPath"]) / "scratch/.agy_goals_hook_state.json" if payload.get("artifactDirectoryPath") else None
    cid = conv_id or "default"
    mtime = tf.stat().st_mtime_ns if tf.is_file() else 0
    tf_str = str(tf.resolve())

    def load_st() -> dict:
        try:
            return json.loads(sf.read_text(encoding="utf-8")) if sf else {}
        except Exception:
            return {}

    def save_st(st: dict) -> None:
        if sf:
            try:
                sf.parent.mkdir(parents=True, exist_ok=True)
                sf.write_text(json.dumps(st), encoding="utf-8")
            except OSError:
                pass

    if ev == "SessionStart" and has_open:
        st = load_st()
        st[cid] = {"path": tf_str, "mtime_ns": mtime, "step_idx": 0}
        save_st(st)
        tail = f"\n`{rel}` is paused (`<!-- paused -->`): treat as context only unless the user asks." if doc["paused"] else f"\nThe user's goal outranks summaries. Keep `{rel}` updated as you work."
        return emit({"injectSteps": [{"systemMessage": {"systemMessage": summarize(rel, doc, include_mockup=True) + tail}}]})

    if ev == "PreInvocation" and has_open and int(payload.get("invocationNum") or 0) == 0:
        step = int(payload.get("initialNumSteps") or 0)
        st = load_st()
        prev = st.get(cid) or {}
        if prev.get("mtime_ns") is None:
            st[cid] = {"path": tf_str, "mtime_ns": mtime, "step_idx": step}
            save_st(st)
            return emit({})
        changed = prev.get("mtime_ns") != mtime or (bool(prev.get("path")) and prev.get("path") != tf_str)
        stale = (not doc["paused"]) and (step - int(prev.get("step_idx", step))) >= REMIND_STEPS
        if not (changed or stale):
            return emit({})
        st[cid] = {"path": tf_str, "mtime_ns": mtime, "step_idx": step}
        save_st(st)
        prefix = f"`{rel}` was edited (if by the user, their text stands). " if changed else "Step back and check the goal. "
        file_bytes = tf.stat().st_size if tf.is_file() else 0
        return emit({"injectSteps": [{"systemMessage": {"systemMessage": prefix + summarize(rel, doc, include_mockup=changed, file_bytes=file_bytes)}}]})

    if ev == "Stop" and (not doc["paused"]) and in_prog and not payload.get("continuationActive") and payload.get("terminationReason") == "NO_TOOL_CALL" and payload.get("fullyIdle") is not False:
        return emit({"decision": "continue", "reason": f"`{rel}` still has in-progress item(s): {'; '.join(i['title'] for i in in_prog[:3])}. If a background job or subagent will wake you, name it and stop. If waiting on the user, add `Needs you: <question> (default: ...)` and act on your default. Otherwise take the next step or update `{rel}` (`[x]`, `[!]`, or `[ ]`)."})
    return emit({})


# --- Setup helper ---

def cmd_enable(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="agy_goals.py enable")
    ap.add_argument("--settings", type=Path, default=Path.home() / ".gemini/antigravity-cli/settings.json")
    ap.add_argument("--replace-default", action="store_true")
    ap.add_argument("--disable", action="store_true")
    args = ap.parse_args(argv)

    sp = args.settings.expanduser()
    data = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else {}
    if args.disable:
        data["statusLine"] = {"type": "", "command": "", "enabled": True}
        msg = "Disabled custom statusLine"
    else:
        installed = Path.home() / ".gemini/config/plugins/agy-goals/scripts/agy_goals.py"
        if installed.is_file():
            cmd_path = "~/.gemini/config/plugins/agy-goals/scripts/agy_goals.py"
        else:
            script = Path(__file__).resolve()
            try:
                cmd_path = "~/" + script.relative_to(Path.home().resolve()).as_posix()
            except ValueError:
                cmd_path = str(script)
        cmd = f"python3 {cmd_path} statusline"
        data["statusLine"] = {"type": "command", "command": cmd, "enabled": True, "stack_with_default": not args.replace_default}
        msg = f"Enabled statusLine -> {cmd}"
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"{msg} in {sp}\nRestart agy (for example `agy -c`) for the change to take effect.")
    return 0


if __name__ == "__main__":
    sub = sys.argv[1] if len(sys.argv) > 1 else ""
    if sub == "statusline":
        raise SystemExit(cmd_statusline())
    if sub == "hook":
        raise SystemExit(cmd_hook())
    if sub == "enable":
        raise SystemExit(cmd_enable(sys.argv[2:]))
    sys.stderr.write("Usage: agy_goals.py <statusline|hook|enable>\n")
    raise SystemExit(2)
