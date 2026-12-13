---
name: review-sweep
description: Runs a full code-review sweep on a branch or commit range in a fixed order (/code-review max, then silent-failure-hunter, pr-test-analyzer, comment-analyzer and the project's own reviewer agent), then dedupes and verifies the findings. Also updates itself: checks the third-party reviewers for new versions and changes and records them here. Use when the user asks for a full, thorough or comprehensive review, a review sweep, a pre-merge review of a PR, or to update the review sweep.
---

# Review sweep

Self-contained: needs Claude Code, the `code-review` skill and the `pr-review-toolkit` plugin.
Everything else is optional and skipped when missing.

## The sweep

Target: a commit range `BASE..HEAD` or a PR branch, in the project's own folder or worktree.
Reviews are read-only: tell every reviewer to edit nothing, commit nothing and run no full
test suite (a single test file is fine).

```
- [ ] 1. /code-review max                        (main session, alone)
- [ ] 2. pr-review-toolkit:silent-failure-hunter
- [ ] 3. pr-review-toolkit:pr-test-analyzer
- [ ] 4. pr-review-toolkit:comment-analyzer
- [ ] 5. the project's own reviewer agent         (skip if the project has none)
- [ ] 6. dedupe and verify
- [ ] 7. report (and record, if a ledger is installed)
```

1. **`/code-review max`**: call the Skill tool with `code-review`, args `max BASE..HEAD`, in
   the main session. Never from a subagent: started that way its coordinator ends before its
   finders report and its verify step never runs. Wait for it to finish.
2. to 5. **The four agents**: start them in one message so they run in parallel; the order
   above is the order to list and report them in. Give each the range, the read-only rule and
   this format: a numbered list of `severity (must-fix / should-fix / nit), file:line,
   one-line summary, failure scenario`, ending `FINDINGS: <n>`. Step 5 is the project's
   reviewer agent if `.claude/agents/` defines one (in eruduin-RPG, `duskmoor-reviewer`).
6. **Dedupe and verify**: merge the reports into distinct issues (most repeat). Check each
   with a failing test, a repro, or a clear reading of the code. Findings /code-review max
   left unverified get the same check. Mark the rest unverified.
7. **Report** distinct issues by severity, with which step found each. If the `ledgerdemain`
   command exists, record each run and finding with `ledgerdemain review` (its skill says
   how). Fixing is a separate step the user asks for.

Cost: step 1 is the costly one (about $32 of notional tokens on a 15-file diff on
2026-12-12, and it helped hit the 5-hour usage limit). Warn the user before a large diff.

Not in the sweep: Greptile (paid per review; only when the user asks), `/code-review ultra`
(only the user can start it), and cleanup tools (`/simplify`, `code-simplifier`), which edit
code and so run after the fixes.

## Why these five

From 17 reviews of one 6-commit range (2026-12-12, 25 problems): every other tool's finds
were all found by one of these too. Dropped: /code-review low, medium, high, xhigh;
pr-review-toolkit code-reviewer (Opus, Sonnet, Haiku) and type-design-analyzer;
multipass-code-review; ponytail-review; security-review; the project reviewer at low effort.
One sample: the update below revisits it.

## Update

Run when the user asks to update the review sweep, or on its schedule.

1. **Versions**: `claude --version` and `claude plugin list`. Compare with the table below.
2. **Changes**: for each tool whose version changed, read its changelog or README (the
   plugin's folder, or its repository) and note what changed for reviewing: new agents or
   skills, removed ones, model or level changes. For Greptile, read its docs and changelog
   on the web for tier, price and review-feature changes.
3. **Evidence**: if `ledgerdemain` is installed, run `ledgerdemain review report --since
   <last update date>`. Propose a change to the five only when at least two sweeps show it:
   a dropped tool finding what none of the five found, or one of the five fully overlapped.
4. **Write it down here**: update the versions table, add a dated line to the changelog,
   and change the steps only for a proposal the user approves. Commit the skill's repository
   if it is one; never push.
5. Tell the user what changed, in a few lines.

### Versions

| Tool | Version | Checked |
|---|---|---|
| Claude Code (`/code-review`) | 2.1.346 | 2026-12-12 |
| pr-review-toolkit | 1.0.1 | 2026-12-12 |
| greptile plugin | 1.3.1 | 2026-12-12 |
| multipass-code-review | synced, no version | 2026-12-12 |

### Changelog

- 2026-12-12: first version. Order set by the user: /code-review max, silent-failure-hunter,
  pr-test-analyzer, comment-analyzer, the project's reviewer agent.
