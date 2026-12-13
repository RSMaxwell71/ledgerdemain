---
name: review-sweep
description: Runs the full code-review sweep on a branch or commit range, in a fixed order chosen from the review ledger, then dedupes, verifies and records the findings. Starts with /code-review max, then the reviewers no other tool fully overlapped. Use when the user asks for a full, thorough or comprehensive review, a review sweep, "every reviewer", or a pre-merge review of a PR.
---

# Review sweep

Each step below earned its place by finding something that no other single tool found, in the
17-review run of 2026-12-12 (PR 84, `b03fef29..dbc283e2`). Tools whose finds were all also
found by another one tool were dropped: /code-review low, medium, high and xhigh;
pr-review-toolkit:code-reviewer (Opus, Sonnet, Haiku); type-design-analyzer; ponytail-review;
security-review. That was one sample of 25 problems: revisit the list when the ledger
(`ledgerdemain review report`) says otherwise.

## Before you start

- Target: a commit range `BASE..HEAD` (or the PR's branch). Work in the project's worktree.
- Reviews are read-only. Tell every reviewer: edit nothing, commit nothing, do not run the
  full test suite (they run in parallel); a single test file is fine.
- Cost: step 1 alone used about $32 of notional tokens on a 15-file diff and helped hit the
  5-hour usage limit. Say so to the user before a large diff.

## Steps

Copy this checklist and tick it off:

```
- [ ] 1. /code-review max            (main session, alone)
- [ ] 2. the parallel batch           (6 agents in one message)
- [ ] 3. dedupe and verify
- [ ] 4. record in the ledger
- [ ] 5. report
```

**1. `/code-review max` first, in the main session.** Call the Skill tool with
`code-review` and args `max BASE..HEAD`. Never start it from a subagent: run that way, its
coordinator ends before its finders report and its own verify step never runs (seen
2026-12-12). Wait for it to finish before step 2.

**2. The parallel batch.** Send these six Agent calls in one message, each given the same
range, the read-only rules above, and this report format: a numbered list, each item
`severity (must-fix / should-fix / nit), file:line, one-line summary, failure scenario`,
ending `FINDINGS: <n>`.

| Agent | What it adds |
|---|---|
| `pr-review-toolkit:silent-failure-hunter` | dropped input, errors shown nowhere |
| `pr-review-toolkit:pr-test-analyzer` | missing tests for the changed paths |
| `pr-review-toolkit:comment-analyzer` | stale comments, docstrings, user-facing text |
| general-purpose running the `multipass-code-review:multipass-code-review` skill | a second full pass with its own personas |
| the project's own reviewer agent (e.g. `duskmoor-reviewer`), default effort | the project's contracts and rules |
| the same reviewer agent with `effort: low` | found different items than default |

Skip the last two in a project with no reviewer agent of its own.

**3. Dedupe and verify.** Merge the reports into distinct issues (most repeat). Verify each
with a failing test, a repro, or a clear reading of the code; mark the rest unverified. A
finding /code-review max reported unverified gets the same check.

**4. Record in the ledger** (the `ledgerdemain` skill, Review ledger section): one
`run add` per reviewer with its agent id, each finding with `finding add`, verdicts with
`finding set`, repeats as `--duplicate-of` the first run's finding, in the order above.

**5. Report** to the user: distinct issues by severity, which tool found each, and the
cost per run from `ledgerdemain review report`. Fixing is a separate step the user asks for.

## Not in the sweep

- Greptile: paid per review; trigger it by hand only when the user asks, after this sweep.
- `/code-review ultra`: only the user can start it.
- Code cleanup (`/simplify`, `pr-review-toolkit:code-simplifier`): it edits code, so it runs
  after the fixes, never in the read-only sweep.
