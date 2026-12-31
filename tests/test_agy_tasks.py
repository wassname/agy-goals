"""Compact end-to-end tests for agy_tasks.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/agy_tasks.py"


def run(sub: str, payload: dict | None = None, extra: list[str] | None = None) -> str:
    cmd = [sys.executable, str(SCRIPT), sub, *(extra or [])]
    return subprocess.run(cmd, input=json.dumps(payload) if payload is not None else None, text=True, capture_output=True, check=True).stdout


class TestAgyTasks(unittest.TestCase):
    def test_statusline_layout_log_cutoff_and_five_line_cap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(run("statusline", {"cwd": td}), "")
            p = Path(td) / "goals.md"
            p.write_text(
                "# Goal\nVerify layer 16.\n\n- [x] Done\n- [/] Active\n  - [x] Sub done\n  - [/] Sub wip\n"
                + "".join(f"- [ ] Extra {i}\n" for i in range(20))
                + "```md\n- [ ] Fenced\n```\n## Log\n- [ ] Ignored\n- Needs you: pick A?\n- You should know: tradeoff.\n",
                encoding="utf-8",
            )
            out = run("statusline", {"cwd": td, "terminal_width": 100})
            self.assertLessEqual(len(out.strip().splitlines()), 5)
            for want in ("\033]8;;file://", "Verify layer 16.", "Sub wip", "Needs you:", "You should know:"):
                self.assertIn(want, out)
            for nope in ("Done", "Sub done", "Fenced", "Ignored"):
                self.assertNotIn(nope, out)

    def test_hooks_verifier_gate_goal_lock_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d, art, tr = Path(td), Path(td) / "art", Path(td) / "tr.jsonl"
            art.mkdir()
            tr.write_text("", encoding="utf-8")
            gm = d / "goals.md"
            gm.write_text("# Goal\nUser goal.\n\n- [/] Goal one\n  - [/] Sub A\n", encoding="utf-8")

            # SessionStart + cache-safe PreInvocation + edit detection
            s = json.loads(run("hook", {"hookEventName": "SessionStart", "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)}))
            self.assertIn("User goal.", s["injectSteps"][0]["systemMessage"]["systemMessage"])
            self.assertEqual(json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 2, "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)})), {})
            time.sleep(0.02)
            gm.write_text(gm.read_text() + "  - [ ] Sub B\n", encoding="utf-8")
            p = json.loads(run("hook", {"hookEventName": "PreInvocation", "invocationNum": 0, "initialNumSteps": 4, "cwd": td, "workspacePaths": [td], "conversationId": "c", "artifactDirectoryPath": str(art)}))
            self.assertIn("was edited", p["injectSteps"][0]["systemMessage"]["systemMessage"])

            # PreToolUse: sub-task allowed, unverified level-1 [x] denied, # Goal rewrite asks
            def ptu(tgt: str, rep: str) -> dict:
                return json.loads(run("hook", {"hookEventName": "PreToolUse", "transcriptPath": str(tr), "toolCall": {"name": "edit_file", "args": {"Path": str(gm), "Target": tgt, "Replacement": rep}}}))

            self.assertEqual(ptu("  - [/] Sub A", "  - [x] Sub A")["decision"], "allow")
            self.assertEqual(ptu("- [/] Goal one", "- [x] Goal one")["decision"], "deny")
            self.assertEqual(ptu("User goal.", "Rewritten.")["decision"], "ask")

            # Real SYSTEM_MESSAGE from task-verifier unlocks [x]; subsequent code edit re-locks it
            tr.write_text("\n".join([
                json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": '"task-verifier"'}}]}),
                json.dumps({"type": "GENERIC", "source": "MODEL", "content": '{"conversationId": "abc123"}'}),
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": "[Message] sender=abc123 content=VERDICT: PASS\nCHECKS:\n- a.py: ok"}),
            ]) + "\n", encoding="utf-8")
            self.assertEqual(ptu("- [/] Goal one", "- [x] Goal one")["decision"], "allow")
            with tr.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "tool_calls": [{"name": "edit_file", "args": {"Path": '"/tmp/x.py"'}}]}) + "\n")
            self.assertEqual(ptu("- [/] Goal one", "- [x] Goal one")["decision"], "deny")

            # Stop nudges once, never loops
            base = {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, "cwd": td, "workspacePaths": [td]}
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": False}))["decision"], "continue")
            self.assertEqual(json.loads(run("hook", {**base, "continuationActive": True})), {})

    def test_enable_and_disable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "settings.json"
            run("enable", extra=["--settings", str(cfg)])
            self.assertIn("agy_tasks.py statusline", json.loads(cfg.read_text())["statusLine"]["command"])
            run("enable", extra=["--settings", str(cfg), "--disable"])
            self.assertEqual(json.loads(cfg.read_text())["statusLine"]["command"], "")


if __name__ == "__main__":
    unittest.main()
