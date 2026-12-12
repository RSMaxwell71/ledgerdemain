# Ledgerdemain

The sleight of hand that tells you where the tokens went. Cross-project diagnostics for
Claude Code: what work costs, what it finds, and whether routing it elsewhere pays.

## What lives here

| Folder | What it does |
|---|---|
| `review-ledger/` | Records every code review (internal and Greptile): tokens, model, effort, findings, verdicts, cost per real problem. Spec: `review-ledger/SPEC.md`. |
| `jev-router/` | The Jev prompt classifier hook, `deepseek-run`, the route-* agents, and the routing evaluation notes (`TODO.md`). |

## One skill, one command

To avoid skill sprawl there is one skill, `ledgerdemain`, and one command, `ledgerdemain`,
with a subcommand per tool (`ledgerdemain review ...`, `ledgerdemain route ...`). A new
diagnostic is a new subcommand and a new section of the skill, never a new skill.

## Install

`./install.sh` links the code into `~/.claude` (hooks, agents, skill) and the command into
`~/.local/bin`. The live files in `~/.claude` are links into this repo, so edit here.

## Data stays out of the repo

- Review ledger database: `~/.claude/review-ledger/ledger.db`
- Router log, on/off flag and the DeepSeek key: `~/.claude/jev-router/`

Never commit a key, a database or a log (`.gitignore` covers them).
