#!/bin/sh
# Weekly: the review-sweep skill's Update procedure, headless. Log and a desktop notice.
LOG="$HOME/.claude/review-ledger/sweep-update.log"
cd "$HOME/Projects/apps/ledgerdemain" || exit 1
{ echo "== $(date -Is)"
  claude -p "/review-sweep update. Run its Update section. Headless: no user to approve, so do not change the sweep's steps; only update the versions table and the changelog (note any proposal there as 'proposed, awaiting the user'), commit, and end with a 3-line summary." \
    --permission-mode acceptEdits \
    --allowedTools "Read Edit Write WebSearch WebFetch Bash(claude --version) Bash(claude plugin list) Bash(ledgerdemain review report:*) Bash(git add:*) Bash(git commit:*) Bash(git log:*) Bash(git diff:*)"
} >>"$LOG" 2>&1
command -v notify-send >/dev/null && notify-send "review-sweep update" "$(tail -n 3 "$LOG")"
