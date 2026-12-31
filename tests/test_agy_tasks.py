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
    def test_hierarchical_parse_and_log_cutoff(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "task.md"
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
                "- 2026-12-31: Baseline verified in outputs/base.json\n\n"
                "## Appendix\n"
                "- [ ] Checkbox inside appendix must be ignored\n",
                encoding="utf-8",
            )
            doc = tasklib.parse_task_doc(p)
            self.assertEqual(doc["goal_statement"], "Verify layer 16 steering stability.")
            self.assertEqual(len(doc["goals"]), 2)
            self.assertEqual(doc["goals"][0]["status"], "done")
            self.assertEqual(len(doc["goals"][1]["tasks"]), 3)
            self.assertTrue(all("Fake" not in i["title"] for i in doc["flat"]))
            self.assertTrue(all("ignored" not in i["title"] for i in doc["flat"]))


class TestStatusLine(unittest.TestCase):
    def test_empty_dir_prints_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = run_script(STATUSLINE, {"cwd": td, "terminal_width": 100})
            self.assertEqual(out, "")

    def test_renders_clickable_goal_and_collapses_done(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "task.md"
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
                "  - [ ] Hidden pending subtask\n",
                encoding="utf-8",
            )
            out = run_script(STATUSLINE, {"cwd": td, "terminal_width": 110})
            self.assertIn("\033]8;;file://", out)
            self.assertIn("Ship clean CLI widget.", out)
            self.assertIn("1/3", out)
            self.assertIn("Running step", out)
            self.assertNotIn("Done goal", out)
            self.assertNotIn("Finished step", out)
            self.assertNotIn("Hidden pending subtask", out)

    def test_all_done_collapses_to_single_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "task.md").write_text("- [x] One\n- [x] Two\n", encoding="utf-8")
            out = run_script(STATUSLINE, {"cwd": td, "terminal_width": 100})
            self.assertEqual(len(out.strip().splitlines()), 1)
            self.assertIn("2/2", out)


class TestHooks(unittest.TestCase):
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

            # SessionStart injects summary and records mtime baseline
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

            # PreInvocation invocationNum=1 stays silent (cache-safe)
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

            # PreInvocation turn 1 with unchanged file stays silent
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

            # External edit triggers immediate PreInvocation update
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
            self.assertIn("was updated", h["injectSteps"][0]["systemMessage"]["systemMessage"])

            # Stop nudges once when [/] remains, never loops when continuationActive=True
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
