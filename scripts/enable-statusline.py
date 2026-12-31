#!/usr/bin/env python3
"""Wire (or disable) the agy-tasks statusLine widget in ~/.gemini/antigravity-cli/settings.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_SETTINGS = Path.home() / ".gemini" / "antigravity-cli" / "settings.json"


def default_command_path() -> str:
    script = (Path(__file__).resolve().parent / "statusline.py").resolve()
    home = Path.home().resolve()
    try:
        rel = script.relative_to(home)
        return "~/" + rel.as_posix()
    except ValueError:
        return str(script)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Configure Antigravity CLI statusLine to run agy-tasks/scripts/statusline.py."
    )
    parser.add_argument(
        "--settings",
        type=Path,
        default=DEFAULT_SETTINGS,
        help="Path to Antigravity CLI settings.json (default: ~/.gemini/antigravity-cli/settings.json)",
    )
    parser.add_argument(
        "--replace-default",
        action="store_true",
        help="Replace the built-in status bar instead of stacking below it.",
    )
    parser.add_argument(
        "--disable",
        action="store_true",
        help="Remove the agy-tasks command from statusLine and revert to default.",
    )
    args = parser.parse_args()

    settings_path: Path = args.settings.expanduser()
    if settings_path.is_file():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"Could not parse {settings_path}: {exc}\n")
            return 1
        if not isinstance(data, dict):
            sys.stderr.write(f"Expected JSON object in {settings_path}\n")
            return 1
    else:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        data = {}

    if args.disable:
        data["statusLine"] = {"type": "", "command": "", "enabled": True}
        action = "Disabled custom statusLine"
    else:
        cmd = default_command_path()
        data["statusLine"] = {
            "type": "command",
            "command": cmd,
            "enabled": True,
            "stack_with_default": not args.replace_default,
        }
        action = f"Enabled statusLine -> {cmd}"

    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"{action} in {settings_path}")
    print("Restart agy (for example `agy -c`) for the change to take effect.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
