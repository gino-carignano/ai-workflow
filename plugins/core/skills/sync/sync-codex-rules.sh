#!/bin/sh
# Codex CLI does not run plugin hooks, so the core rules reach it through a managed block in its global AGENTS.md.
set -eu

usage() { echo "usage: $0 [--check]" >&2; exit 2; }

check_only=0
case "${1:-}" in
  "") ;;
  --check) check_only=1 ;;
  *) usage ;;
esac

rules_script="$(cd "$(dirname "$0")/../../scripts" && pwd)/rules.sh"
codex_home="${CODEX_HOME:-$HOME/.codex}"
start='<!-- ai-workflow:core:start -->'
end='<!-- ai-workflow:core:end -->'

if [ ! -d "$codex_home" ]; then
  echo "skip: Codex is not set up ($codex_home not found)"
  exit 0
fi

# Codex reads a non-empty global AGENTS.override.md instead of AGENTS.md.
target="$codex_home/AGENTS.md"
if [ -s "$codex_home/AGENTS.override.md" ]; then
  target="$codex_home/AGENTS.override.md"
fi

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

block="$tmp_dir/block.md"
{
  echo "$start"
  echo "<!-- Managed by the ai-workflow plugin: Claude Code refreshes this block at session start; with Codex alone, run the plugin's sync skill. Edits inside the block are overwritten. -->"
  "$rules_script"
  echo "$end"
} > "$block"

result="$tmp_dir/result.md"
if [ ! -f "$target" ]; then
  cp "$block" "$result"
  action="created"
elif grep -qxF "$start" "$target"; then
  awk -v start="$start" -v end="$end" -v blockfile="$block" '
    $0 == start { while ((getline line < blockfile) > 0) print line; skip = 1; next }
    $0 == end { skip = 0; next }
    !skip { print }
  ' "$target" > "$result"
  action="updated"
else
  { cat "$target"; echo; cat "$block"; } > "$result"
  action="appended"
fi

if [ -f "$target" ] && cmp -s "$target" "$result"; then
  echo "ok: up to date ($target)"
  exit 0
fi

if [ "$check_only" -eq 1 ]; then
  echo "stale: $target needs a sync"
  exit 1
fi

[ -f "$target" ] && cp "$target" "$target.bak"
cp "$result" "$target"
echo "$action: $target"
