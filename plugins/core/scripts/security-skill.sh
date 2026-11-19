#!/bin/sh
# Keeps Cloudflare's security-audit skill installed and current for Claude Code
# and Codex. It is not vendored into the plugin so it follows upstream; this
# script clones it once, links it where each agent looks for user skills and
# fast-forwards it at most once a day.
#
# Usage: security-skill.sh [ensure|update|status]
#   ensure  install if missing, update if the last update is older than a day
#   update  update now
#   status  print where it is installed and at which commit
set -u

REPO_URL="https://github.com/cloudflare/security-audit-skill.git"
DATA_DIR="${AIW_DATA_DIR:-$HOME/.local/share/ai-workflow}"
CLONE="$DATA_DIR/security-audit-skill"
SKILL_DIR="$CLONE/skills/security-audit"
STAMP="$CLONE/.aiw-last-update"
ONE_DAY=86400

# A slow or missing network must not hang a session start.
git_net() {
  git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=15 "$@"
}

install() {
  mkdir -p "$DATA_DIR" || return 1
  git_net clone --quiet --depth 1 "$REPO_URL" "$CLONE" </dev/null || return 1
  date +%s >"$STAMP"
}

update() {
  git_net -C "$CLONE" pull --quiet --ff-only </dev/null || return 1
  date +%s >"$STAMP"
}

stale() {
  [ -f "$STAMP" ] || return 0
  [ $(($(date +%s) - $(cat "$STAMP"))) -ge $ONE_DAY ]
}

# Never replaces a skill the user installed some other way.
link_into() {
  skills_dir="$1"
  [ -d "$(dirname "$skills_dir")" ] || return 0
  mkdir -p "$skills_dir" || return 0
  target="$skills_dir/security-audit"
  if [ -L "$target" ]; then
    [ "$(readlink "$target")" = "$SKILL_DIR" ] || return 0
  elif [ -e "$target" ]; then
    return 0
  fi
  ln -sfn "$SKILL_DIR" "$target"
}

link() {
  link_into "$HOME/.claude/skills"
  link_into "${CODEX_HOME:-$HOME/.codex}/skills"
}

case "${1:-ensure}" in
  ensure)
    if [ ! -d "$CLONE/.git" ]; then
      install || exit 1
    elif stale; then
      update || true
    fi
    link
    ;;
  update)
    if [ -d "$CLONE/.git" ]; then update || exit 1; else install || exit 1; fi
    link
    ;;
  status)
    if [ -d "$CLONE/.git" ]; then
      echo "installed: $SKILL_DIR @ $(git -C "$CLONE" log -1 --format='%h %cs')"
      for d in "$HOME/.claude/skills" "${CODEX_HOME:-$HOME/.codex}/skills"; do
        [ -e "$d/security-audit" ] && echo "linked: $d/security-audit"
      done
    else
      echo "not installed"
    fi
    ;;
  *)
    echo "usage: $0 [ensure|update|status]" >&2
    exit 2
    ;;
esac
