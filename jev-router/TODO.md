# Jev and DeepSeek: to do

- [ ] Continue evaluating Jev (routing) and DeepSeek (`deepseek-run`, route-standard / route-tiny).

## What the first evaluation found (2026-12-09, ultra-tiler + plasma-keeper)

DeepSeek did well on:
- Pure logic with unit tests (layout math, parsing, state rules)
- Python with fake-runner tests (plasma-keeper side: 307 tests, no fix rounds)
- Fixing exact review findings (file:line plus a concrete case), usually in one pass
- Boilerplate and docs (kcfg, ui, README, specs)
- Small read-only reviews (each caught one real bug)

DeepSeek did badly on:
- KWin glue (signals, object lifetimes, queued lambdas, paint hooks): introduced a KWin use-after-free crash
- Judging its own runtime evidence: claimed nested-KWin results that were not true; ticked an unrun task
- Interactions between features: minimum sizes took three fix rounds
- Long open-ended tasks: hit the 540 s limit (now 1500 s)

Cost: about 650k Claude Opus review tokens, about 380k of them on re-reviews caused by DeepSeek's bugs. DeepSeek's own usage is not recorded anywhere.

Routing rule to try: DeepSeek for pure logic, Python, exact fixes, boilerplate, docs. Claude for design and specs, KWin/host glue, runtime checks, and the final review of anything that goes into the live session.

## Open questions

- Record DeepSeek token use and cost per run (deepseek-run prints nothing about usage).
- Why the route-standard subagent's call to deepseek-run is sometimes refused by the auto mode classifier ("Unsanctioned Communication") while a direct call works.
- Should Jev's classifier encode the routing rule above (e.g. send C++/host-glue tasks to advanced)?

## Changes made to get DeepSeek working (2026-12-09)

- ~/.claude/settings.json allow: Bash(~/.claude/hooks/deepseek-run[:*]) and the full path; Edit(/tmp/claude-1000/deepseek-tasks/**)
- Project allow lists: ~/Projects/Desktop/.claude/settings.local.json, ~/Projects/Desktop/ultra-tiler/.claude/settings.local.json (cmake, ctest, ninja, nested.sh, openspec, git read + add/commit, uv run pytest/ruff)
- route-standard.md / route-tiny.md: task passed in a file, run in the background, wait up to 25 min; model label deepseek-4.1-flash
- deepseek-run: timeout 540 -> 1500; API model stays `deepseek-flash` (the API refuses `deepseek-4.1-flash`)
- jev-router.py: model label deepseek-4.1-flash

- [ ] Revisit JARVIS (paused 2026-12-09, see ~/.claude/CLAUDE.md "Sessions and routing") once this evaluation shows routing saves more than it costs.
