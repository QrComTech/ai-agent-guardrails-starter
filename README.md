# ai-agent-guardrails-starter

One rulebook (`AGENTS.md`) that every AI coding tool reads, plus enforced command guardrails for the
tools that support hooks. It works with Claude Code, Kiro, Cursor, GitHub Copilot, Codex and Gemini.
Python 3 standard library only.

- `AGENTS.md`: the team rulebook. Edit it for your project.
- `guardrails.json`: the single source of command rules (regexes plus prefixes).
- `guard.py`: the PreToolUse hook that blocks a shell command when a regex matches.
- `sync.py`: generates each tool's config from the two files above and checks everything.
- `tests/`: unit tests for the guard, the hook payloads and the generated files.

## Quick start

1. Copy these files into your repository, or use this one as a template.
2. Edit `AGENTS.md`: replace the `<your-repo>` placeholders and adjust the autonomy table.
3. Run `python3 sync.py` to generate the tool files, then `python3 sync.py check` to verify them.
   Commit the generated files so every teammate gets them.

Try the guard by hand:

```
python3 guard.py --test "git push --force origin main"   # BLOCK (...)
python3 guard.py --test "git status"                     # ALLOW
```

## What is generated

| File | Read by |
|---|---|
| `CLAUDE.md`, `.claude/settings.json` | Claude Code |
| `.kiro/agents/guarded.json` | Kiro CLI (run it with the `guarded` agent) |
| `.cursor/rules/agents.mdc` | Cursor |
| `.github/copilot-instructions.md` | GitHub Copilot |
| `GEMINI.md` | Gemini CLI |
| `AGENTS.md` (not generated) | Codex and any tool that reads it |

Each generated file says it is generated. Edit `guardrails.json` or `AGENTS.md`, then re-run `sync.py`.

## Add a rule

1. Add an object to `deny` in `guardrails.json` with `why`, `regex` and `prefixes`. Start the regex with
   `(?s)` and make it match the whole command, because the guard uses `fullmatch`.
2. Add at least one deny probe and one allow probe to `PROBES` in `sync.py`.
3. Run `python3 sync.py && python3 sync.py check && python3 -m unittest discover -s tests`.

`production_examples` in `guardrails.json` lists the kinds of rules teams add next: production deploys,
database migrations, secret changes and cloud resource deletion. They are notes, not active rules.

## What is and is not enforced

| Tool | Reads `AGENTS.md` | Command enforcement |
|---|---|---|
| Claude Code | yes | Yes. A PreToolUse hook runs the regexes. Prefix deny rules in `settings.json` add a second layer, but they match only the start of a command, so they are weaker than the hook. |
| Kiro CLI | yes | Yes. The `guarded` agent has `deniedCommands` regexes, shell deny globs and a preToolUse hook running `guard.py`. |
| Cursor | yes | No. Instructions only. |
| GitHub Copilot | yes | No. Instructions only. |
| Gemini CLI | yes | No. Instructions only. |
| Codex | yes | No. Instructions only. |

Limits that apply everywhere:

- A prompt is advice. Only the hook and the regexes block anything, and only in tools that run them.
- Regexes read the command text. A command built at run time, or run from a script the agent writes, can slip past.
- A bare `git push` on `main` looks the same as a push from a branch, so it is not blocked.
- If `guardrails.json` is missing or invalid, `guard.py` blocks every shell command (it fails closed).
- For real protection, also turn on branch protection and required reviews on your Git host.

## License

MIT. See `LICENSE`.

---

Need this set up for your team? QrComTech — https://qrcomtech.com/services/ai-agent-enablement/
