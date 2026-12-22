#!/usr/bin/env python3
"""PreToolUse guard: block shell commands that guardrails.json denies.

Wired as a pre-tool hook by sync.py into the Kiro agent (preToolUse) and Claude Code
(.claude/settings.json PreToolUse). The harness passes the tool call as JSON on stdin; exit
code 2 blocks the call and returns stderr to the model. Any other input is allowed (exit 0).

    python3 guard.py                  hook mode (JSON on stdin)
    python3 guard.py --test "<cmd>"   print BLOCK/ALLOW for one command

Fails closed only for a command it can read and match; if the rules file is missing or broken it
blocks every shell command, because a silent pass would remove the guardrail. Stdlib only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RULES = Path(__file__).resolve().parent / "guardrails.json"


def load() -> list[tuple[re.Pattern, str]]:
    g = json.loads(RULES.read_text(encoding="utf-8"))
    return [(re.compile(r["regex"]), r["why"]) for r in g["deny"]]


def find_command(obj) -> str | None:
    """Return the shell command from a hook payload (Kiro or Claude Code shapes)."""
    if isinstance(obj, dict):
        ti = obj.get("tool_input") or obj.get("toolInput") or obj.get("input") or obj.get("arguments")
        if isinstance(ti, str):
            try:
                ti = json.loads(ti)
            except ValueError:
                pass
        if isinstance(ti, dict) and isinstance(ti.get("command"), str):
            return ti["command"]
        if isinstance(obj.get("command"), str) and ("tool_name" in obj or "toolName" in obj):
            return obj["command"]
        for v in obj.values():
            c = find_command(v)
            if c:
                return c
    elif isinstance(obj, list):
        for v in obj:
            c = find_command(v)
            if c:
                return c
    return None


def verdict(cmd: str, rules) -> str | None:
    for rx, why in rules:
        if rx.fullmatch(cmd):
            return why
    return None


def main(argv: list[str]) -> int:
    try:
        rules = load()
    except Exception as e:  # noqa: BLE001 - any failure must block, not pass
        print(f"guard: cannot load {RULES.name} ({e}); blocking shell commands until fixed", file=sys.stderr)
        return 2
    if "--test" in argv:
        i = argv.index("--test") + 1
        if i >= len(argv):
            print("usage: guard.py --test \"<command>\"", file=sys.stderr)
            return 1
        why = verdict(argv[i], rules)
        print(f"BLOCK ({why})" if why else "ALLOW")
        return 0
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    cmd = find_command(payload)
    if not cmd:
        return 0
    why = verdict(cmd, rules)
    if why:
        print(f"Blocked by team guardrail ({why}). See AGENTS.md section 2; "
              "if a human approved this, ask them to run it.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
