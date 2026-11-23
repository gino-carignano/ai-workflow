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
