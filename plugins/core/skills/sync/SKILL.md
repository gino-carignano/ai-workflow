---
name: sync
description: Copy the ai-workflow core rules into Codex's global AGENTS.md, inside a managed block, so Codex follows them in every project. Codex CLI does not run plugin hooks, so this is how the always-on rules reach it. Claude Code's session hook already runs it silently; run it by hand when Codex is used without Claude Code, or when the user asks to sync or check the rules in Codex.
argument-hint: "[--check]"
---

# Sync rules to Codex

Run `sync-codex-rules.sh`, next to this file. Pass `--check` through when the user asked only to check.

The script writes to the user's global Codex instructions (`~/.codex/AGENTS.md`, or `AGENTS.override.md` when that one is in use). It only touches the block between `<!-- ai-workflow:core:start -->` and `<!-- ai-workflow:core:end -->` and keeps a `.bak` copy of the file before changing it. When your sandbox blocks writing outside the project, ask the user to approve the command.

Report the script's result in one line:

- `created`, `appended`, `updated`: the rules are in place from the next Codex session on.
- `ok: up to date`: nothing changed.
- `stale` (with `--check`): the block is outdated; offer to run the sync.
- `skip`: Codex is not set up on this machine, nothing to do.

## Security skill

Codex without Claude Code also misses the session hook that installs Cloudflare's `security-audit` skill. After the rules, run `security-skill.sh ensure` from the plugin's `scripts` folder (it clones the skill once, links it into `~/.codex/skills` and `~/.claude/skills`, and updates it at most once a day), then `security-skill.sh status`, and report its one-line result. It needs the network; when the sandbox blocks it, ask the user to approve the command.
