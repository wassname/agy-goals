"""Compact end-to-end tests for agy_goals.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/agy_goals.py"
ANSI_RE = re.compile(r"\x1b\][^\x1b]*\x1b\\|\x1b\[[0-9;]*m")


def run(sub: str, payload: dict | None = None, extra: list[str] | None = None) -> str:
    cmd = [sys.executable, str(SCRIPT), sub, *(extra or [])]
    return subprocess.run(cmd, input=json.dumps(payload) if payload is not None else None, text=True, capture_output=True, check=True).stdout


class TestAgyGoals(unittest.TestCase):
    def test_statusline_layout_width_safety_now_paused_and_five_line_cap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(run("statusline", {"cwd": td}), "")
            p = Path(td) / "goals.md"
            p.write_text(
                "# Goal\nVerify layer 16 steering stability across a long sentence that must truncate cleanly.\n\n"
                "Extra detail paragraph for agent and verifier only, hidden from widget.\n\n"
                "## Result mock-up\n- [ ] Mockup checkbox must stay hidden\n\n"
                "## Slop: Notes\n- [ ] Slop draft checkbox hidden\n\n"
                "## Goals\n"
                "- [x] Done\n- [/] Active goal with a fairly long title\n  - [x] Sub done\n  - [/] Sub wip\n"
                + "".join(f"- [ ] Extra {i}\n" for i in range(20))
                + "```md\n- [ ] Fenced\n```\n"
                "## Could look done without being done\n- [ ] Trap checkbox hidden\n"
                "## Log\n- [ ] Ignored\n"
                "- Needs you: pick A or B for the long experiment?\n"
                "- You should know: " + ("long tradeoff explanation " * 8) + "\n",
                encoding="utf-8",
            )
            for width in (80, 120):
                out = run("statusline", {"cwd": td, "terminal_width": width})
                lines = out.strip().splitlines()
                self.assertLessEqual(len(lines), 5)
                for ln in lines:
                    self.assertLessEqual(len(ANSI_RE.sub("", ln)), width - 2, f"clipped at w={width}: {ln!r}")
            plain = ANSI_RE.sub("", out)
            self.assertIn("\033]8;;file://", out)
            for want in ("Verify layer 16", "2. Active goal", "Sub wip", "Needs you:", "You should know:"):
                self.assertIn(want, plain)
            for nope in ("Done", "Sub done", "Fenced", "Ignored", "Extra detail", "Mockup checkbox", "Slop draft", "Trap checkbox"):
                self.assertNotIn(nope, plain)

            # Pure search goal (no checkboxes) + Now: + <!-- paused -->
            p.write_text("<!-- paused -->\n# Goal\nFind metastable states.\n\n## Log\n- Now: sweeping layer 16\n", encoding="utf-8")
            p_plain = ANSI_RE.sub("", run("statusline", {"cwd": td, "terminal_width": 100}))
            self.assertIn("(paused)", p_plain)
            self.assertIn("→ Now: sweeping layer 16", p_plain)

            # Multiple active goals: show Goal 1 + 1 subtask, Goal 2, and exact +2 more (4 open total)
            p.write_text(
                "# Goal\nFour goals.\n\n"
                "1. [/] G1\n  - [/] S1a\n  - [/] S1b\n"
                "2. [/] G2\n  - [/] S2a\n"
                "3. [/] G3\n4. [ ] G4\n",
                encoding="utf-8",
            )
            m_plain = ANSI_RE.sub("", run("statusline", {"cwd": td, "terminal_width": 100}))
            for want in ("1. G1", "S1a", "2. G2", "+2 more"):
                self.assertIn(want, m_plain)
            self.assertNotIn("S1b", m_plain)

            # Now: surfaces even when subtasks are active (unless both Needs you & You should know fill footer)
            p.write_text(
                "# Goal\nDreamer goal.\n\n"
                "1. [/] G1\n  - [/] S1a\n  - [ ] S1b\n"
                "2. [ ] G2\n3. [ ] G3\n\n"
                "## Log\n- Now: following pueue 3531\n",
                encoding="utf-8",
            )
            now_plain = ANSI_RE.sub("", run("statusline", {"cwd": td, "terminal_width": 100}))
            self.assertLessEqual(len(now_plain.strip().splitlines()), 5)
            for want in ("1. G1", "S1a", "+2 more", "→ Now: following pueue 3531"):
                self.assertIn(want, now_plain)

            # Two active goals + Now: + You should know: fits cleanly in 5 lines showing G1, G2, Now, and YSK
            p.write_text(
                "# Goal\nFour goals.\n\n"
                "1. [/] G1\n  - [/] S1a\n"
                "2. [/] G2\n  - [/] S2a\n"
                "3. [x] G3\n4. [ ] G4\n\n"
                "## Log\n- Now: running Vast Step 2\n- You should know: fixed dose 0.32\n",
                encoding="utf-8",
            )
            cc_plain = ANSI_RE.sub("", run("statusline", {"cwd": td, "terminal_width": 100}))
            self.assertLessEqual(len(cc_plain.strip().splitlines()), 5)
            for want in ("1. G1", "2. G2", "→ Now: running Vast Step 2", "You should know: fixed dose 0.32"):
                self.assertIn(want, cc_plain)

            # All three footer lines (Now + Needs you + You should know) all render together without dropping Now
            p.write_text(
                "# Goal\nFour goals.\n\n"
                "1. [/] G1\n  - [/] S1a\n"
                "2. [ ] G2\n\n"
                "## Log\n- Now: running Turn 7\n- Needs you: push v1.5 now?\n- You should know: fixed dose 0.32\n",
                encoding="utf-8",
            )
            all3_plain = ANSI_RE.sub("", run("statusline", {"cwd": td, "terminal_width": 100}))
            self.assertEqual(len(all3_plain.strip().splitlines()), 5)
            for want in ("1. G1", "→ Now: running Turn 7", "Needs you: push v1.5 now?", "You should know: fixed dose 0.32"):
                self.assertIn(want, all3_plain)

            # Numbered checklist, unparseable file, and -[] typo
            p.write_text("1. [x] First\n2. [/] Second goal\n  - [ ] Sub\n", encoding="utf-8")
            num_plain = ANSI_RE.sub("", run("statusline", {"cwd": td, "terminal_width": 100}))
            self.assertIn("2. Second goal", num_plain)
            self.assertNotIn("2. 2.", num_plain)
            p.write_text("## Log\nonly log text\n", encoding="utf-8")
            self.assertIn("no # Goal or - [ ] items parsed", run("statusline", {"cwd": td, "terminal_width": 100}))
            p.write_text("- [] Missing space checkbox\n", encoding="utf-8")
            self.assertIn("Missing space checkbox", run("statusline", {"cwd": td, "terminal_width": 100}))

    def test_hooks_verifier_gate_mockup_lock_slop_pause_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d, art, tr = Path(td), Path(td) / "art", Path(td) / "tr.jsonl"
            art.mkdir()
            tr.write_text("", encoding="utf-8")
            gm = d / "goals.md"
            gm.write_text(
                "# Goal\nUser goal.\n\n- [x] Dup goal\n- [/] Dup goal\n  - [/] Sub A\n\n"
                "## Result mock-up\nTable with baseline vs steered.\n\n"
                "## Could look done without being done\nRepetitive text.\n\n"
                "## Slop: Notes\nDraft note.\n",
                encoding="utf-8",
            )

            # SessionStart includes trap + mockup; PostToolUse keeps agent edits silent; user edit triggers injection
            s = json.loads(run("hook", {"hookEventName": "SessionStart", "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)}))
            smsg = s["injectSteps"][0]["systemMessage"]["systemMessage"]
            for want in ("User goal.", "Could look done without being done:", "Result mock-up:"):
                self.assertIn(want, smsg)
            time.sleep(0.02)
            gm.write_text(gm.read_text() + "  - [ ] Agent subtask\n", encoding="utf-8")
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PostToolUse", "conversationId": "c", "artifactDirectoryPath": str(art), "toolCall": {"name": "edit_file", "args": {"Path": str(gm)}}})), {})
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 2, "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)})), {})
            time.sleep(0.02)
            gm.write_text(gm.read_text() + "  - [ ] User subtask\n", encoding="utf-8")
            p = json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 4, "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)}))
            self.assertIn("was edited", p["injectSteps"][0]["systemMessage"]["systemMessage"])

            # PreToolUse: sub-task & Slop allowed; approved Result mock-up, # Goal, and unverified duplicate [x] denied
            def ptu(tgt: str, rep: str) -> dict:
                return json.loads(run("hook", {"hookEventName": "PreToolUse", "transcriptPath": str(tr), "toolCall": {"name": "edit_file", "args": {"Path": str(gm), "Target": tgt, "Replacement": rep}}}))

            self.assertEqual(ptu("  - [/] Sub A", "  - [x] Sub A")["decision"], "allow")
            self.assertEqual(ptu("Draft note.", "Updated slop note.")["decision"], "allow")
            self.assertEqual(ptu("Table with baseline vs steered.", "Changed mockup.")["decision"], "deny")
            self.assertEqual(ptu("User goal.", "Rewritten.")["decision"], "deny")
            self.assertEqual(ptu("- [/] Dup goal", "- [x] Dup goal")["decision"], "deny")

            # Real task-verifier PASS unlocks duplicate [x]; code edit re-locks it; YSK is gated to task-verifier
            self.assertEqual(ptu("Draft note.", "Draft note.\n- You should know: agent made this up")["decision"], "deny")
            tr.write_text("\n".join([
                json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": '"task-verifier"'}}]}),
                json.dumps({"type": "GENERIC", "source": "MODEL", "content": '{"conversationId": "abc123"}'}),
                # >1 MB filler between invoke_subagent and reused verifier reply to test full-file streaming
                json.dumps({"type": "GENERIC", "source": "MODEL", "content": "x" * (1100 * 1024)}),
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": "[Message] sender=abc123 content=VERDICT: PASS\nCHECKS:\n- a.py: ok\nYOU SHOULD KNOW: fixed dose 0.32"}),
            ]) + "\n", encoding="utf-8")
            self.assertEqual(ptu("- [/] Dup goal", "- [x] Dup goal")["decision"], "allow")
            self.assertEqual(ptu("Draft note.", "Draft note.\n- You should know: fixed dose 0.32")["decision"], "allow")
            with tr.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "tool_calls": [{"name": "edit_file", "args": {"Path": '"/tmp/x.py"'}}]}) + "\n")
            self.assertEqual(ptu("- [/] Dup goal", "- [x] Dup goal")["decision"], "deny")

            # Deleting/clearing a resolved You should know: is always allowed, even with empty transcript
            tr.write_text("", encoding="utf-8")
            gm.write_text(gm.read_text() + "\n## Log\n- You should know: old caveat\n", encoding="utf-8")
            self.assertEqual(ptu("- You should know: old caveat", "")["decision"], "allow")

            # New goal file via write_file cannot fabricate You should know:, unless carried forward from -v1.md
            gdir = d / ".agents/goals"
            gdir.mkdir(parents=True)
            v1 = gdir / "abc123-v1.md"
            v1.write_text("# Goal\nV1.\n\n1. [/] G1\n\n## Log\n- You should know: verified caveat\n", encoding="utf-8")
            v2 = gdir / "abc123-v2.md"
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PreToolUse", "transcriptPath": str(tr), "toolCall": {"name": "write_file", "args": {"Path": str(v2), "Content": "# Goal\nV2.\n\n1. [/] G1\n\n## Log\n- You should know: fabricated\n"}}}) )["decision"], "deny")
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PreToolUse", "transcriptPath": str(tr), "toolCall": {"name": "write_file", "args": {"Path": str(v2), "Content": "# Goal\nV2.\n\n1. [/] G1\n\n## Log\n- You should know: verified caveat\n"}}}) )["decision"], "allow")

            # Oversized goal file (>10 KB) gets a gentle bloat hint on PreInvocation and caps long lines
            gm.write_text(gm.read_text() + "\n" + ("- 2027-01-01: " + "verbose log " * 40 + "\n") * 25, encoding="utf-8")
            big_p = json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 40, "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)}))
            self.assertIn("keep `## Log` to 1-line dated pointers", big_p["injectSteps"][0]["systemMessage"]["systemMessage"])

            # PostToolUse records stepIdx so creating goals.md mid-session doesn't immediately trigger a stale reminder
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PostToolUse", "conversationId": "c2", "stepIdx": 75, "artifactDirectoryPath": str(art), "toolCall": {"name": "write_file", "args": {"Path": str(gm)}}})), {})
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 82, "cwd": td, "workspacePaths": [td], "conversationId": "c2", "artifactDirectoryPath": str(art)})), {})

            # Stop nudges once, never loops, and stays silent when <!-- paused --> is set
            base = {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, "cwd": td, "workspacePaths": [td]}
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": False}))["decision"], "continue")
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": True})), {})
            gm.write_text("<!-- paused -->\n" + gm.read_text(), encoding="utf-8")
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": False})), {})

    def test_session_scoped_versioned_plans_isolation_and_closed_marker(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d, art, tr = Path(td), Path(td) / "art", Path(td) / "tr.jsonl"
            art.mkdir()
            tr.write_text("", encoding="utf-8")
            gdir = d / ".agents/goals"
            gdir.mkdir(parents=True)
            v1 = gdir / "4664ac-v1.md"
            v1.write_text("# Goal\nSession A v1.\n\n1. [/] First outcome\n  - [/] Sub 1\n", encoding="utf-8")

            cid_a = "d4665515-1df6-4a6a-84f9-cc72fd4664ac"
            cid_b = "11111111-2222-3333-4444-555555abcdef"

            # Session A sees 4664ac-v1.md; sibling Session B stays completely clean (no cross-pane leak)
            out_a = ANSI_RE.sub("", run("statusline", {"cwd": td, "conversation_id": cid_a, "terminal_width": 100}))
            self.assertIn("4664ac-v1.md", out_a)
            self.assertIn("Session A v1.", out_a)
            self.assertEqual(run("statusline", {"cwd": td, "conversation_id": cid_b, "terminal_width": 100}), "")
            self.assertEqual(json.loads(run("hook", {"hookEventName": "SessionStart", "cwd": td, "workspacePaths": [td], "conversationId": cid_b, "artifactDirectoryPath": str(art)})), {})

            # PreToolUse protects session-scoped files just like goals.md
            ptu = json.loads(run("hook", {"hookEventName": "PreToolUse", "conversationId": cid_a, "transcriptPath": str(tr), "toolCall": {"name": "edit_file", "args": {"Path": str(v1), "Target": "Session A v1.", "Replacement": "Changed."}}}))
            self.assertEqual(ptu["decision"], "deny")
            ptu_x = json.loads(run("hook", {"hookEventName": "PreToolUse", "conversationId": cid_a, "transcriptPath": str(tr), "toolCall": {"name": "edit_file", "args": {"Path": str(v1), "Target": "1. [/] First outcome", "Replacement": "1. [x] First outcome"}}}))
            self.assertEqual(ptu_x["decision"], "deny")

            # Replan writes -v2.md: plugin picks highest vN automatically and preserves -v1.md
            v2 = gdir / "4664ac-v2.md"
            v2.write_text("# Goal\nSession A v2.\n\n1. [/] Updated outcome\n", encoding="utf-8")
            out_a2 = ANSI_RE.sub("", run("statusline", {"cwd": td, "conversation_id": cid_a, "terminal_width": 100}))
            self.assertIn("4664ac-v2.md", out_a2)
            self.assertIn("Session A v2.", out_a2)

            # <!-- closed --> clears statusline & hooks even if a repo-root goals.md also exists, while keeping saved files
            (d / "goals.md").write_text("# Goal\nShared root.\n\n1. [/] Root goal\n", encoding="utf-8")
            v2.write_text("<!-- closed -->\n" + v2.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(run("statusline", {"cwd": td, "conversation_id": cid_a, "terminal_width": 100}), "")
            self.assertEqual(json.loads(run("hook", {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, "continuationActive": False, "cwd": td, "workspacePaths": [td], "conversationId": cid_a})), {})
            # Session B (no session file of its own) still falls back to repo-root goals.md
            out_b = ANSI_RE.sub("", run("statusline", {"cwd": td, "conversation_id": cid_b, "terminal_width": 100}))
            self.assertIn("Shared root.", out_b)

            # Non-git subdirectory must NOT escape upward to an unrelated parent goals.md unless inside a git repo
            sub = d / "untracked_sub"
            sub.mkdir()
            self.assertEqual(run("statusline", {"cwd": str(sub), "conversation_id": cid_b, "terminal_width": 100}), "")
            (d / ".git").mkdir()
            self.assertIn("Shared root.", ANSI_RE.sub("", run("statusline", {"cwd": str(sub), "conversation_id": cid_b, "terminal_width": 100})))

    def test_enable_and_disable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "settings.json"
            run("enable", extra=["--settings", str(cfg)])
            self.assertIn("agy_goals.py statusline", json.loads(cfg.read_text())["statusLine"]["command"])
            run("enable", extra=["--settings", str(cfg), "--disable"])
            self.assertEqual(json.loads(cfg.read_text())["statusLine"]["command"], "")


if __name__ == "__main__":
    unittest.main()
