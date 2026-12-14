# Ledgerdemain: rules for coding agents

Cross-project diagnostics for Claude Code. See README.md.

## Repo rules

- One skill (`skill/SKILL.md`, linked as `ledgerdemain`) and one command (`ledgerdemain`).
  A new diagnostic is a subcommand plus a skill section, never a new skill.
- The live copies in ~/.claude are links into this repo (install.sh); edit here.
- Data, logs and keys stay in ~/.claude (review-ledger/, jev-router/), never in the repo.
- Python standard library only. Do not add dependencies.
- Tests: `python3 -m unittest discover -s review-ledger`. They must pass before a pull request.
- Never print or commit the DeepSeek or TypeSafe keys.

## Two-lane rules

This repo uses two lanes. Lane A (Claude) writes specs, issues and reviews.
Lane B (the coding agent) implements one issue at a time.

If you are the Lane B agent:

- Work on exactly one GitHub issue, in its own branch named `issue-<number>-<short-name>`.
- Read the issue and the spec it points to. Do only what the issue asks.
- Do not change requirements, design, or anything the issue lists as out of scope.
- If the issue is unclear or conflicts with the code, stop and say so in the pull request.
  Do not guess.
- New logic that makes a choice, loops, reads input, or handles keys gets at least one test.
- Run the tests. Open a pull request that names the issue and lists any decisions you made.
- Never merge your own pull request.
