#!/bin/sh
# Single source of the rules text, so Claude's context and Codex's copy never drift apart.
dir="$(dirname "$0")"
cat "$dir/../rules/core.md"

criteria="$(cd "$dir/../references" && pwd)/quality-criteria.md"
printf '\n## Quality criteria file\n\n- %s\n' "$criteria"

language="${CLAUDE_PLUGIN_OPTION_LANGUAGE:-}"
if [ -n "$language" ]; then
  printf '\n## Language\n\n- Replies to the user are in %s.\n' "$language"
fi

# Ponytail's always-on rules come from its pinned clone (external-skills.sh), demoted one heading level.
ponytail="${AIW_DATA_DIR:-$HOME/.local/share/ai-workflow}/ponytail/AGENTS.md"
if [ "${CLAUDE_PLUGIN_OPTION_PONYTAIL:-auto}" != "off" ] && [ -f "$ponytail" ]; then
  printf '\n## Ponytail: the smallest complete change\n\n'
  sed -e '/^# /d' -e '/^(Yes, this file/d' -e 's/^## /### /' "$ponytail"
  cat "$dir/../rules/ponytail-overrides.md"
fi
