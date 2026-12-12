---
name: ledgerdemain
description: Diagnostics of Claude's own work across projects. Review ledger - after ANY code review finishes (the code-review skill at any level, pr-review-toolkit agents, project reviewer agents such as duskmoor-reviewer, multipass-code-review, Workflow reviews, Greptile reviews), record the run and its cost, then record each finding with its verdict once checked. Use without being asked.
---

# Ledgerdemain

Diagnostics of Claude's own work. Each diagnostic is one section below.

## Review ledger

What each code review costs, per problem found. Tool: `ledgerdemain review` (in `~/.local/bin`)
(Python, standard library; database `~/.claude/review-ledger/ledger.db`; spec
`~/.claude/review-ledger/SPEC.md`). Record every review without being asked, including runs that
found nothing. Run the commands from the project folder (the project is read from its git remote).

### 1. After an internal review finishes, record the run

```
ledgerdemain review run add --session S --agent A [--agent A2] [--workflow W] \
  --reviewer R [--level L] --pr N --branch B --commits X..Y
```

- The tool sums the tokens itself from the transcripts, child agents included. Do not count them.
- Session id `S`: the name of the newest `*.jsonl` in `~/.claude/projects/<cwd with / and . as ->/`
  (`ls -t ~/.claude/projects/-home-...-proj/*.jsonl | head -1`).
- Agent id `A`: the `agentId` in the Agent tool's result or the task notification; or
  `ls ~/.claude/projects/<proj>/<S>/subagents/` and read `agent-*.meta.json`
  (`agentType`, `description`).
- Workflow id `W` (`wf_...`): from the Workflow tool's result. For a workflow that also builds,
  pass only the reviewer agents with `--agent` (their ids are in
  `<S>/workflows/<W>.json`, `workflowProgress`).
- A review that ran in the main session (a low-level `/code-review`): `--inline-skill code-review
  --from <ISO time the review started>`.
- `--reviewer`: the skill or agent type (`code-review`, `pr-review-toolkit:code-reviewer`,
  `duskmoor-reviewer`, ...). `--level`: the review's own level (`low`..`max`, `ultra`), if any.
- Each reviewer agent of a review is its own run, so reviewers can be compared.

### 2. Record each finding, then its verdict once checked

```
ledgerdemain review finding add --run ID --file F --line N --reported must-fix --summary "..."
ledgerdemain review finding set FID --verdict real-fixed --fix SHA [--severity P1] [--duplicate-of FID2]
ledgerdemain review finding list [--run ID]
```

- Verdicts: `real-fixed`, `real-deferred` (fix = the backlog task), `already-fixed`, `not-real`,
  `duplicate`, `unverified` (the default). Set one only after a check: a failing test, a repro or
  a clear reading of the code.
- When a bug was already reported by another reviewer, set `--duplicate-of` the earlier finding.
- Severity (our judgment): P0 data loss, secret shown, security hole or crash on the main path;
  P1 wrong behaviour a user will hit; P2 edge case or missing check; P3 nit.

### 3. Greptile

When a Greptile review completes, fetch it with the Greptile MCP and import it. The outputs are
large: save each to a file (the tool result is saved to a file when too big; use that path).

```
ledgerdemain review greptile import review.json comments.json [--tier basic|plus|apex] --project OWNER/REPO
```

- `review.json`: `get_code_review` for the review id (from `list_code_reviews` with the repo and
  PR number). `comments.json`: `list_merge_request_comments` with `greptileGenerated: true`.
- The tier is read from the "Review tier" badge; pass `--tier` when the badge is missing.
  Basic 1, Plus 3, Apex 10 credits; $1 a credit. Import is safe to repeat.
- A security-feature charge the user reports: `ledgerdemain review run extra-charge --run ID --usd X --note "..."`.
- Then set verdicts as in step 2.

### 4. Report

`ledgerdemain review report [--project OWNER/REPO] [--since 2026-12-01]`: per reviewer, level, model
and effort: runs, findings, real, unverified, precision, unique real finds, tokens, dollars or
credits, and cost per finding and per real finding.

### Rules

- One-line plain summaries and file paths only. Never store code, secrets or game content.
- Dollars for Claude runs are notional on a subscription (API prices in `prices.toml`).
