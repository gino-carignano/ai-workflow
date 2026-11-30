#!/bin/sh
# Keeps third-party skills installed for Claude Code and Codex without vendoring them
# into the plugin. Each entry of external-skills.conf is cloned once and its skills are
# linked where each agent looks for user skills. An unpinned entry follows upstream and
# is fast-forwarded at most once a day; a pinned one stays on its ref and is used only
# when that ref resolves to the commit the conf names.
#
# Usage: external-skills.sh [ensure|update|status] [name...]   (no name: every entry)
set -u

dir="$(cd "$(dirname "$0")" && pwd)"
CONF="${AIW_EXTERNAL_SKILLS:-$dir/external-skills.conf}"
DATA_DIR="${AIW_DATA_DIR:-$HOME/.local/share/ai-workflow}"
ONE_DAY=86400

# A slow or missing network must not hang a session start.
git_net() {
  git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=15 "$@"
}

head_of() {
  git -C "$1" rev-parse HEAD 2>/dev/null
}

stale() {
  [ -f "$1/.aiw-last-update" ] || return 0
  [ $(($(date +%s) - $(cat "$1/.aiw-last-update"))) -ge $ONE_DAY ]
}

# Brings the clone to its pinned commit, or removes it so nothing unvetted gets linked.
pin() {
  clone="$1" ref="$2" sha="$3"
  [ "$(head_of "$clone")" = "$sha" ] && return 0
  if [ -d "$clone/.git" ]; then
    git_net -C "$clone" fetch --quiet --depth 1 origin "refs/tags/$ref:refs/tags/$ref" </dev/null \
      && git -C "$clone" checkout --quiet "$ref" 2>/dev/null
  fi
  [ "$(head_of "$clone")" = "$sha" ] && return 0
  rm -rf "$clone"
  echo "$(basename "$clone"): $ref is not $sha, not installed" >&2
  return 1
}

fetch() {
  mode="$1" url="$2" ref="$3" sha="$4" clone="$5"
  if [ ! -d "$clone/.git" ]; then
    mkdir -p "$DATA_DIR" || return 1
    if [ -n "$ref" ]; then
      git_net clone --quiet --depth 1 --branch "$ref" "$url" "$clone" </dev/null 2>/dev/null || return 1
    else
      git_net clone --quiet --depth 1 "$url" "$clone" </dev/null || return 1
      date +%s >"$clone/.aiw-last-update"
    fi
  elif [ -z "$ref" ] && { [ "$mode" = update ] || stale "$clone"; }; then
    git_net -C "$clone" pull --quiet --ff-only </dev/null && date +%s >"$clone/.aiw-last-update"
  fi
  [ -z "$ref" ] || pin "$clone" "$ref" "$sha"
}

# Never replaces a skill the user installed some other way.
link_into() {
  skills_dir="$1" source="$2"
  [ -d "$(dirname "$skills_dir")" ] || return 0
  mkdir -p "$skills_dir" || return 0
  target="$skills_dir/$(basename "$source")"
  if [ -L "$target" ]; then
    [ "$(readlink "$target")" = "$source" ] || return 0
  elif [ -e "$target" ]; then
    return 0
  fi
  ln -sfn "$source" "$target"
}

action="${1:-ensure}"
[ $# -gt 0 ] && shift
case "$action" in ensure|update|status) ;; *) echo "usage: $0 [ensure|update|status] [name...]" >&2; exit 2 ;; esac

status=0
while IFS='|' read -r name url ref sha skills; do
  case "$name" in ''|\#*) continue ;; esac
  if [ $# -gt 0 ]; then
    case " $* " in *" $name "*) ;; *) continue ;; esac
  fi
  clone="$DATA_DIR/$(basename "$url" .git)"
  if [ "$action" = status ]; then
    if [ -d "$clone/.git" ]; then
      echo "$name: $clone @ $(git -C "$clone" log -1 --format='%h %cs')${ref:+ ($ref)}"
    else
      echo "$name: not installed"
    fi
    continue
  fi
  if ! fetch "$action" "$url" "$ref" "$sha" "$clone"; then
    status=1
    continue
  fi
  for skill in $skills; do
    link_into "$HOME/.claude/skills" "$clone/$skill"
    link_into "${CODEX_HOME:-$HOME/.codex}/skills" "$clone/$skill"
  done
done <"$CONF"
exit $status
