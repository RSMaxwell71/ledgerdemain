# Review ledger: what each code review costs, per problem found

Status: draft spec, 2026-12-12. Applies to every project that uses Greptile.

## Goal

For every code review, internal or Greptile, record what it cost and what it found, so the
cost per real problem can be compared by reviewer, skill, level, model and effort.

## Words used here

- Run: one review of one target (a PR, a branch or a diff). A Workflow review with many
  agents is one run.
- Finding: one problem a run reports.
- Real finding: a finding that a check confirmed (a failing test, a repro, or a clear reading
  of the code).
- Cost per problem: what the run cost, divided by the number of findings. The ledger shows two
  figures: per finding, and per real finding.

## What is recorded

### Run

| Field | Meaning |
|---|---|
| id | ledger number |
| project | git remote (e.g. RSMaxwell71/eruduin-RPG); falls back to the folder name |
| target | PR number, branch, and the commit range reviewed |
| source | `internal` or `greptile` |
| reviewer | skill or agent: `code-review`, `pr-review-toolkit:code-reviewer`, `pr-review-toolkit:silent-failure-hunter`, `duskmoor-reviewer`, `multipass-code-review`, `greptile` ... |
| level | the review's own level: code-review `low`..`max`/`ultra`; Greptile tier `basic`, `plus`, or the 10-credit tier |
| model | e.g. claude-opus-5-5 (one row per model when a run used more than one) |
| effort | the agent's effort setting (low..max), read from the transcript |
| tokens | input, cache write, cache read, output, thinking (output) — per model |
| usd | tokens times the price table (below) |
| credits | Greptile only: credits charged for the tier |
| started, finished | times |
| session, agents | Claude session id and agent ids, so the numbers can be checked |

### Finding

| Field | Meaning |
|---|---|
| run | the run that reported it |
| file, line | where |
| summary | one line, plain English |
| severity_reported | what the reviewer said: must-fix / should-fix / nit, or Greptile's P0..P3 |
| severity | our judgment, on one scale (below) |
| verdict | `real-fixed`, `real-deferred` (sent to the backlog), `already-fixed` (stale), `not-real`, `duplicate`, `unverified` |
| duplicate_of | the earlier finding it repeats (same bug, another run or reviewer) |
| fix | the commit that fixed it, or the backlog task |

Severity scale (our judgment):
- P0: data loss, a secret shown to the wrong person, a security hole, or a crash on the main path.
- P1: wrong behaviour a user will hit.
- P2: wrong behaviour in an edge case, or a missing check.
- P3: a nit: wording, style, a comment.

## Where the numbers come from

- Claude tokens: read after the fact from the session's transcripts in
  `~/.claude/projects/<project>/<session>/subagents/agent-*.jsonl`. Each message holds
  `message.model`, `message.usage` (input, cache_creation, cache_read, output), `effort`,
  `attributionSkill` and `attributionAgent`. Each agent's `.meta.json` holds `agentType` and
  `parentAgentId`, so a run's whole agent tree (reviewers, verifiers) is summed. A review that
  ran in the main session (a low-level /code-review) is summed from the main transcript's
  messages whose `attributionSkill` is the review skill. No hook is needed.
- Greptile: read through the Greptile MCP. `get_code_review` gives the commit, times and
  `metadata.strictness`; the summary body carries the tier badge ("Review tier: plus").
  `list_merge_request_comments` gives the findings and their P badge. Greptile does not report
  tokens, so its cost is credits (and dollars, once the credit price is set).

## Price table

`~/.claude/review-ledger/prices.toml`, USD per million tokens, from the Duskmoor price table
(referee/narration/llm.py) — check them against the current Anthropic price page before
trusting the dollar figures:

| Model | Input | Cache write (5 min) | Cache read | Output |
|---|---|---|---|---|
| claude-opus-5-5 | 4.00 | 5.00 (1.25 x input) | 0.20 | 20.00 |
| claude-sonnet-5-5 | 2.00 | 2.50 | 0.20 | 10.00 |
| claude-haiku-5-5 | 0.10 | 0.125 | 0.01 | 0.50 |

A 1-hour cache write is priced at 2 x input. Thinking tokens are output.
On a subscription the dollars are notional (what the API would charge); the token counts are
exact either way.

Greptile tiers: basic = 1 credit, plus = 3 credits, apex = 10 credits; one credit = $1
(plus = $3, the user, 2026-12-12). Greptile's security features are charged apart; the user
gives that cost when one is triggered, and it is added to that run as an extra charge.

## How it is used

A command-line tool, `review-ledger` (Python standard library only, one SQLite file at
`~/.claude/review-ledger/ledger.db`), and a global skill that tells Claude when to use it.

Claude records every review automatically (the user, 2026-12-12), without being asked.

1. After an internal review finishes, Claude runs
   `review-ledger run add --session S --agent A [--workflow W] --reviewer R --level L --pr N --commits X..Y`.
   The tool sums the tokens itself.
2. After Claude checks the findings (it already does this before fixing), it records each one:
   `review-ledger finding add --run ID --file F --line N --reported must-fix --severity P1 --verdict real-fixed --fix SHA --summary "..."`.
3. After a Greptile review, Claude fetches it through the MCP and pipes the JSON in:
   `review-ledger greptile import --tier plus`. The verdicts are set the same way as in step 2.
4. When one bug is found by two reviewers, the later finding is marked `duplicate` of the
   first. This shows what each reviewer found that the others missed, which is the real
   value of a second reviewer.
5. `review-ledger report [--project P] [--since DATE]` prints, per reviewer + level + model +
   effort: runs, findings, real findings, precision (real / all), unique real finds, tokens,
   dollars or credits, and cost per finding and per real finding.

Example: a run of 1.5 million tokens that reported 5 findings, 3 of them real, costs 300k
tokens a finding and 500k tokens a real finding.

## Rules

- Every review in a project that uses Greptile is recorded, including runs that found
  nothing (they still cost).
- Verdicts are set only after a check; until then a finding is `unverified`.
- The ledger holds file paths and one-line summaries only, never code, secrets or game
  content. It stays on this machine.
- Backfill: PR 84 of eruduin-RPG is entered first, from this session's transcripts and its six
  Greptile reviews, as the first data set.

## Not in this spec

- No automatic hook: the numbers are read after the fact, so nothing slows a session.
- No charts; the report is a table.

## Settled (2026-12-12)

- Tiers: Basic 1, Plus 3, Apex 10 credits; $1 a credit. PR 84's reviews were Plus.
- Security-feature charges: entered by hand when the user reports one.
- Recording is automatic after every review.
