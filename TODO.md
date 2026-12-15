# To do

- review report: the `real` column counts duplicates; `uniq` counts a run's in-run duplicates as unique (the max run showed 27 unique where 10 issues were first found there). Count unique real issues once per issue.
- review report: show run notes (e.g. "returned (none) twice", "fork ended before finders reported") or flag runs that have notes, so suspect runs are visible.
- Skills run from a subagent fork: /code-review max's fork ends before its finders report and its verify step never runs; /code-review low may return "(none)". Record such runs as incomplete, not clean.
- Guard against misfiled findings: refuse `finding add --run N` when the run's project differs from the current repo's, and add `finding move`/`finding delete` (2026-12-12: a plasma-keeper session filed 15 findings under an eruduin-RPG Greptile run).
