#!/usr/bin/env bash
# Link this repo's tools into ~/.claude and ~/.local/bin. Safe to run again.
set -euo pipefail
P="$(cd "$(dirname "$0")" && pwd)"
link() { mkdir -p "$(dirname "$2")"; ln -sfn "$1" "$2"; echo "$2 -> $1"; }
link "$P/jev-router/jev-router.py" ~/.claude/hooks/jev-router.py
link "$P/jev-router/deepseek-run"  ~/.claude/hooks/deepseek-run
link "$P/jev-router/TODO.md"       ~/.claude/jev-router/TODO.md
for a in "$P"/jev-router/agents/*.md; do link "$a" ~/.claude/agents/"$(basename "$a")"; done
if [ -d "$P/skill" ]; then link "$P/skill" ~/.claude/skills/ledgerdemain; fi
for s in "$P"/skills/*/; do link "${s%/}" ~/.claude/skills/"$(basename "$s")"; done
if [ -x "$P/ledgerdemain" ]; then link "$P/ledgerdemain" ~/.local/bin/ledgerdemain; fi
