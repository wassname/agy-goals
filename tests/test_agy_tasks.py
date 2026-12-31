"""Unit and end-to-end tests for agy-tasks (stdlib unittest, zero deps)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
STATUSLINE = SCRIPTS / "statusline.py"
HOOK = SCRIPTS / "task-hook.py"
ENABLE = SCRIPTS / "enable-statusline.py"

sys.path.insert(0, str(SCRIPTS))
import tasklib  # noqa: E402


def run_script(script: Path, payload: dict, cwd: Path | None = None) -> str:
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(cwd or ROOT),
        check=True,
    )
    return proc.stdout


class TestTaskLib(unittest.TestCase):
    def test_hierarchical_parse_log_cutoff_and_callouts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "goals.md"
            p.write_text(
                "# Goal\n"
                "Verify layer 16 steering stability.\n\n"
                "- [x] Build baseline\n"
                "  - [x] Fix prompt\n"
                "- [/] Sweep alpha\n"
                "  - [x] Load data\n"
                "  - [/] Run grid\n"
                "  - [ ] Compare null\n"
                "```md\n"
                "- [ ] Fake fenced checkbox\n"
                "```\n\n"
                "## Log\n"
                "- [ ] Checkbox inside log must be ignored\n"
                "- 2026-12-31: Baseline verified in outputs/base.json\n"
                "- You should know: sweep takes 8 min per alpha.\n"
                "- Needs you: include layer 20 too?\n\n"
                "## Appendix\n"
                "- [ ] Checkbox inside appendix must be ignored\n",
                encoding="utf-8",
            )
            doc = tasklib.parse_task_doc(p)
            self.assertEqual(doc["goal_statement"], "Verify layer 16 steering stability.")
            self.assertEqual(len(doc["goals"]), 2)
            self.assertEqual(doc["goals"][0]["status"], "done")
            self.assertEqual(len(doc["goals"][1]["tasks"]), 3)
            self.assertEqual(doc["you_should_know"], "sweep takes 8 min per alpha.")
            self.assertEqual(doc["needs_you"], "include layer 20 too?")
            self.assertTrue(all("Fake" not in i["title"] for i in doc["flat"]))
            self.assertTrue(all("ignored" not in i["title"] for i in doc["flat"]))


class TestStatusLine(unittest.TestCase):
    def test_empty_dir_stays_silent_even_with_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tr = Path(td) / "transcript.jsonl"
            tr.write_text(
                json.dumps(
                    {
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {
                                "name": "update_steps",
                                "args": {"steps": '[{"status":"in_progress","title":"Transient step"}]'},
                            }
                        ],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            out = run_script(
                STATUSLINE,
                {"cwd": td, "transcript_path": str(tr), "terminal_width": 100},
            )
            self.assertEqual(out, "")

    def test_renders_clickable_goal_callouts_and_collapses_done(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "goals.md"
            p.write_text(
                "# Goal\n"
                "Ship clean CLI widget.\n\n"
                "- [x] Done goal\n"
                "  - [x] Done subtask\n"
                "- [/] Active goal\n"
                "  - [x] Finished step\n"
                "  - [/] Running step\n"
                "  - [ ] Next step\n"
                "- [ ] Pending goal\n"
                "  - [ ] Hidden pending subtask\n\n"
                "## Log\n"
                "- You should know: uses stdlib only.\n"
                "- Needs you: pick default filename?\n",
                encoding="utf-8",
            )
            out = run_script(STATUSLINE, {"cwd": td, "terminal_width": 110})
            self.assertIn("\033]8;;file://", out)
            self.assertIn("goals.md", out)
            self.assertIn("Ship clean CLI widget.", out)
            self.assertIn("1/3", out)
            self.assertIn("Running step", out)
            self.assertIn("Needs you:", out)
            self.assertIn("You should know:", out)
            self.assertLessEqual(len(out.strip().splitlines()), 5)
            self.assertNotIn("Done goal", out)
            self.assertNotIn("Finished step", out)
            self.assertNotIn("Hidden pending subtask", out)

    def test_hard_five_line_cap_with_many_goals(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            many = "# Goal\nHuge project.\n\n" + "\n".join(
                f"- [{'/' if i == 0 else ' '}] Goal {i}\n  - [{'/' if i == 0 else ' '}] Sub {i}.1\n  - [ ] Sub {i}.2\n  - [ ] Sub {i}.3"
                for i in range(25)
            ) + "\n\n## Log\n- Needs you: pick A or B?\n- You should know: tradeoff X.\n"
            (Path(td) / "goals.md").write_text(many, encoding="utf-8")
            out = run_script(STATUSLINE, {"cwd": td, "terminal_width": 100})
            lines = out.strip().splitlines()
            self.assertLessEqual(len(lines), 5)
            self.assertIn("Needs you:", out)
            self.assertIn("You should know:", out)

    def test_all_done_collapses_to_single_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "task.md").write_text("- [x] One\n- [x] Two\n", encoding="utf-8")
            out = run_script(STATUSLINE, {"cwd": td, "terminal_width": 100})
            self.assertEqual(len(out.strip().splitlines()), 1)
            self.assertIn("2/2", out)


class TestHooks(unittest.TestCase):
    def test_pre_tool_use_verifier_gate_and_goal_lock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            goals_md = td_path / "goals.md"
            goals_md.write_text(
                "# Goal\nOriginal user goal.\n\n"
                "- [/] First user goal\n"
                "  - [/] Subtask A\n",
                encoding="utf-8",
            )
            tr = td_path / "transcript.jsonl"
            tr.write_text("", encoding="utf-8")

            # 1. Sub-task [x] is allowed without task-verifier
            res = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreToolUse",
                        "transcriptPath": str(tr),
                        "toolCall": {
                            "name": "edit_file",
                            "args": {
                                "Path": str(goals_md),
                                "Target": "  - [/] Subtask A",
                                "Replacement": "  - [x] Subtask A",
                            },
                        },
                    },
                )
            )
            self.assertEqual(res["decision"], "allow")

            # 2. Level-1 goal [x] WITHOUT task-verifier PASS is DENIED
            res = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreToolUse",
                        "transcriptPath": str(tr),
                        "toolCall": {
                            "name": "edit_file",
                            "args": {
                                "Path": str(goals_md),
                                "Target": "- [/] First user goal",
                                "Replacement": "- [x] First user goal",
                            },
                        },
                    },
                )
            )
            self.assertEqual(res["decision"], "deny")
            self.assertIn("task-verifier", res["reason"])

            # 3. Record real task-verifier invocation + SYSTEM_MESSAGE PASS with cited check
            tr.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "type": "PLANNER_RESPONSE",
                                "source": "MODEL",
                                "tool_calls": [
                                    {
                                        "name": "invoke_subagent",
                                        "args": {"TypeName": '"task-verifier"'},
                                    }
                                ],
                            }
                        ),
                        json.dumps(
                            {
                                "type": "GENERIC",
                                "source": "MODEL",
                                "content": 'Created subagent:\n{"conversationId": "deadbeef-1234"}',
                            }
                        ),
                        json.dumps(
                            {
                                "type": "SYSTEM_MESSAGE",
                                "source": "SYSTEM",
                                "content": (
                                    "[Message] sender=deadbeef-1234 content=VERDICT: PASS\n"
                                    'CHECKS:\n- scripts/task-hook.py: "decision": "deny" -> verified gate'
                                ),
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            # Now level-1 goal [x] is ALLOWED
            res = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreToolUse",
                        "transcriptPath": str(tr),
                        "toolCall": {
                            "name": "edit_file",
                            "args": {
                                "Path": str(goals_md),
                                "Target": "- [/] First user goal",
                                "Replacement": "- [x] First user goal",
                            },
                        },
                    },
                )
            )
            self.assertEqual(res["decision"], "allow")

            # 4. Rewriting # Goal statement prompts user ("ask")
            res = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreToolUse",
                        "transcriptPath": str(tr),
                        "toolCall": {
                            "name": "edit_file",
                            "args": {
                                "Path": str(goals_md),
                                "Target": "Original user goal.",
                                "Replacement": "Sneaky rewritten goal.",
                            },
                        },
                    },
                )
            )
            self.assertEqual(res["decision"], "ask")

            # 5. Editing a non-goal file invalidates earlier PASS -> denied again
            with tr.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "type": "PLANNER_RESPONSE",
                            "source": "MODEL",
                            "tool_calls": [
                                {"name": "edit_file", "args": {"Path": '"/tmp/app.py"'}}
                            ],
                        }
                    )
                    + "\n"
                )
            res = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreToolUse",
                        "transcriptPath": str(tr),
                        "toolCall": {
                            "name": "edit_file",
                            "args": {
                                "Path": str(goals_md),
                                "Target": "- [/] First user goal",
                                "Replacement": "- [x] First user goal",
                            },
                        },
                    },
                )
            )
            self.assertEqual(res["decision"], "deny")
            self.assertIn("re-run task-verifier", res["reason"])

    def test_session_start_pre_invocation_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            art = td_path / "artifacts"
            art.mkdir()
            task_md = td_path / "task.md"
            task_md.write_text(
                "# Goal\nKeep tasks synced.\n\n- [/] First goal\n  - [/] Active task\n",
                encoding="utf-8",
            )

            h = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "SessionStart",
                        "cwd": td,
                        "workspacePaths": [td],
                        "conversationId": "c1",
                        "artifactDirectoryPath": str(art),
                    },
                )
            )
            self.assertIn("injectSteps", h)
            self.assertIn("Keep tasks synced.", h["injectSteps"][0]["systemMessage"]["systemMessage"])

            h = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreInvocation",
                        "invocationNum": 1,
                        "initialNumSteps": 2,
                        "cwd": td,
                        "workspacePaths": [td],
                        "conversationId": "c1",
                        "artifactDirectoryPath": str(art),
                    },
                )
            )
            self.assertEqual(h, {})

            h = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreInvocation",
                        "invocationNum": 0,
                        "initialNumSteps": 2,
                        "cwd": td,
                        "workspacePaths": [td],
                        "conversationId": "c1",
                        "artifactDirectoryPath": str(art),
                    },
                )
            )
            self.assertEqual(h, {})

            time.sleep(0.02)
            task_md.write_text(task_md.read_text() + "  - [ ] Added by user\n", encoding="utf-8")
            h = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "PreInvocation",
                        "invocationNum": 0,
                        "initialNumSteps": 4,
                        "cwd": td,
                        "workspacePaths": [td],
                        "conversationId": "c1",
                        "artifactDirectoryPath": str(art),
                    },
                )
            )
            self.assertIn("was edited", h["injectSteps"][0]["systemMessage"]["systemMessage"])

            s1 = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "Stop",
                        "terminationReason": "NO_TOOL_CALL",
                        "fullyIdle": True,
                        "continuationActive": False,
                        "cwd": td,
                        "workspacePaths": [td],
                    },
                )
            )
            self.assertEqual(s1.get("decision"), "continue")

            s2 = json.loads(
                run_script(
                    HOOK,
                    {
                        "hookEventName": "Stop",
                        "terminationReason": "NO_TOOL_CALL",
                        "fullyIdle": True,
                        "continuationActive": True,
                        "cwd": td,
                        "workspacePaths": [td],
                    },
                )
            )
            self.assertEqual(s2, {})


class TestEnableStatusline(unittest.TestCase):
    def test_enable_and_disable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "settings.json"
            subprocess.run(
                [sys.executable, str(ENABLE), "--settings", str(cfg)],
                check=True,
                capture_output=True,
            )
            data = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertTrue(data["statusLine"]["enabled"])
            self.assertTrue(data["statusLine"]["stack_with_default"])
            self.assertTrue(data["statusLine"]["command"].endswith("statusline.py"))

            subprocess.run(
                [sys.executable, str(ENABLE), "--settings", str(cfg), "--disable"],
                check=True,
                capture_output=True,
            )
            data2 = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertEqual(data2["statusLine"]["command"], "")


if __name__ == "__main__":
    unittest.main()
