# Ledgerdemain

A man spends good money on AI code reviews, then builds an AI tool to find out whether
the AI code reviews were worth the money. This is that tool. The irony is not lost on him.

It keeps a ledger of what each review cost and what it actually found, so you can learn,
per real bug, whether your reviewer is a bargain or a very confident random number generator.

## What's in the box

- `review-ledger/`: records every code review (Claude Code's own, the PR review toolkit,
  Greptile), with tokens, model, effort, findings, and whether each finding was real.
  Divides one by the other. Its first ledger: one 446-commit PR, 28 reviews, 415 findings, about $296 of notional tokens. Ouch.
- `jev-router/`: a hook that asks a classifier whether your prompt deserves the expensive
  model, and sends the small stuff to a cheaper one. Whether it saves more than it costs
  is the open question this repo exists to answer.

## Install

```sh
./install.sh
```

It symlinks everything into `~/.claude` and `~/.local/bin`. Edit the repo, not the links.

## Rules it lives by

- One diagnostics skill, one command. A new diagnostic is a subcommand, not another skill to forget
  about. The one exception is `review-sweep`, the review order the ledger's data picked:
  /code-review max, then silent-failure-hunter, pr-test-analyzer, comment-analyzer and the
  project's own reviewer. It is self-contained (copy `skills/review-sweep` anywhere) and a
  weekly systemd timer (`systemd/`) records new third-party reviewer versions in it.
- Python standard library only. Nothing to install, nothing to break.
- Keys, logs and databases stay in `~/.claude`, never in the repo.

## Warranty

None. See LICENSE (MIT). If it tells you your reviews are a waste of money, it might be
right, or it might be one of the bugs it was built to count.
