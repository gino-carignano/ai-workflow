#!/bin/sh
# Plain stdout from a SessionStart hook is added to the session context.
dir="$(dirname "$0")"
"$dir/rules.sh"

# Codex CLI does not run plugin hooks, so Claude keeps Codex's copy of the rules current.
# Silent and non-fatal: anything printed here would land in Claude's context.
"$dir/../skills/sync/sync-codex-rules.sh" >/dev/null 2>&1 || true

# Cloudflare's security-audit skill stays outside the plugin to follow upstream.
# In the background so a clone or update never delays the session.
if [ "${CLAUDE_PLUGIN_OPTION_SECURITY:-auto}" != "off" ]; then
  "$dir/security-skill.sh" ensure </dev/null >/dev/null 2>&1 &
fi
