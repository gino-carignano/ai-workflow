#!/bin/sh
# Plain stdout from a SessionStart hook is added to the session context.
dir="$(dirname "$0")"
"$dir/rules.sh"

# Codex CLI does not run plugin hooks, so Claude keeps Codex's copy of the rules current.
# Silent and non-fatal: anything printed here would land in Claude's context.
"$dir/../skills/sync/sync-codex-rules.sh" >/dev/null 2>&1 || true

# Third-party skills (Cloudflare's security-audit, Ponytail) stay outside the plugin.
# In the background so a clone or update never delays the session; Ponytail's rules
# join the context from the next session on.
external=""
[ "${CLAUDE_PLUGIN_OPTION_SECURITY:-auto}" != "off" ] && external="security"
[ "${CLAUDE_PLUGIN_OPTION_PONYTAIL:-auto}" != "off" ] && external="$external ponytail"
if [ -n "$external" ]; then
  # shellcheck disable=SC2086
  "$dir/external-skills.sh" ensure $external </dev/null >/dev/null 2>&1 &
fi
