# Proposal: Refuse a finding filed under another project's run (the user, 2026-12-12)

## Why

On 2026-12-12 a plasma-keeper session filed 15 findings under an eruduin-RPG Greptile run.
`review-ledger finding add --run N` checks only that run N exists, so a wrong run number from
another project is accepted silently and the report counts those findings against the wrong
reviewer and project (TODO.md, "Guard against misfiled findings").

## What Changes

- `finding add` compares the run's project with the project the finding belongs to, and
  refuses a mismatch before writing anything.
- The finding's project is the current git repo's (`git_project()`, as `run add` already
  uses), or `--project P` when given, so a finding can be filed from outside the repo.
- Project names match when equal ignoring case, or when one side has no owner part and the
  repository names match (Greptile import stores the bare repository name).

## Not in this change

- `finding move` and `finding delete` (the second half of the TODO item). A separate change.
- Repairing the 15 findings already misfiled. That waits for `finding move`.
- Any change to `run add`, `greptile import`, `finding set` or the report.
