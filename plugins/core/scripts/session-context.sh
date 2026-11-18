#!/bin/sh
# Plain stdout from a SessionStart hook is added to the session context.
dir="$(dirname "$0")"
cat "$dir/../rules/core.md"

# Codex CLI does not run plugin hooks, so Claude keeps Codex's copy of the rules current.
# Silent and non-fatal: anything printed here would land in Claude's context.
"$dir/../skills/sync/sync-codex-rules.sh" >/dev/null 2>&1 || true
