"""Compact end-to-end tests for agy_tasks.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/agy_tasks.py"
ANSI_RE = re.compile(r"\x1b\][^\x1b]*\x1b\\|\x1b\[[0-9;]*m")


def run(sub: str, payload: dict | None = None, extra: list[str] | None = None) -> str:
    cmd = [sys.executable, str(SCRIPT), sub, *(extra or [])]
    return subprocess.run(cmd, input=json.dumps(payload) if payload is not None else None, text=True, capture_output=True, check=True).stdout


class TestAgyTasks(unittest.TestCase):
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

            # Real task-verifier PASS unlocks duplicate [x]; code edit re-locks it
            tr.write_text("\n".join([
                json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": '"task-verifier"'}}]}),
                json.dumps({"type": "GENERIC", "source": "MODEL", "content": '{"conversationId": "abc123"}'}),
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": "[Message] sender=abc123 content=VERDICT: PASS\nCHECKS:\n- a.py: ok"}),
            ]) + "\n", encoding="utf-8")
            self.assertEqual(ptu("- [/] Dup goal", "- [x] Dup goal")["decision"], "allow")
            with tr.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "tool_calls": [{"name": "edit_file", "args": {"Path": '"/tmp/x.py"'}}]}) + "\n")
            self.assertEqual(ptu("- [/] Dup goal", "- [x] Dup goal")["decision"], "deny")

            # PostToolUse records stepIdx so creating goals.md mid-session doesn't immediately trigger a stale reminder
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PostToolUse", "conversationId": "c2", "stepIdx": 75, "artifactDirectoryPath": str(art), "toolCall": {"name": "write_file", "args": {"Path": str(gm)}}})), {})
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 82, "cwd": td, "workspacePaths": [td], "conversationId": "c2", "artifactDirectoryPath": str(art)})), {})

            # Stop nudges once, never loops, and stays silent when <!-- paused --> is set
            base = {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, "cwd": td, "workspacePaths": [td]}
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": False}))["decision"], "continue")
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": True})), {})
            gm.write_text("<!-- paused -->\n" + gm.read_text(), encoding="utf-8")
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": False})), {})

    def test_enable_and_disable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "settings.json"
            run("enable", extra=["--settings", str(cfg)])
            self.assertIn("agy_tasks.py statusline", json.loads(cfg.read_text())["statusLine"]["command"])
            run("enable", extra=["--settings", str(cfg), "--disable"])
            self.assertEqual(json.loads(cfg.read_text())["statusLine"]["command"], "")


if __name__ == "__main__":
    unittest.main()
