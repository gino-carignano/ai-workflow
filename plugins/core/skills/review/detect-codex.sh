#!/bin/sh
# ~/.local/bin is checked too: the official installer puts codex there and it is often missing from non-login PATHs.
if command -v codex >/dev/null 2>&1; then
  command -v codex
elif [ -x "$HOME/.local/bin/codex" ]; then
  echo "$HOME/.local/bin/codex"
fi
