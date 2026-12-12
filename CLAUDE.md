# Ledgerdemain

Cross-project diagnostics for Claude Code. See README.md.

- One skill (`skill/SKILL.md`, linked as `ledgerdemain`) and one command (`ledgerdemain`).
  A new diagnostic is a subcommand plus a skill section, never a new skill.
- The live copies in ~/.claude are links into this repo (install.sh); edit here.
- Data, logs and keys stay in ~/.claude (review-ledger/, jev-router/), never in the repo.
- Python standard library only. Tests: `python3 -m unittest discover -s review-ledger`.
- Never print or commit the DeepSeek or TypeSafe keys.
