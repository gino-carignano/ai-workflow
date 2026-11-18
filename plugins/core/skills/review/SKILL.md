---
name: review
description: Independent review of the local changes (uncommitted, or against a base branch) before a commit or pull request. Uses Codex as the reviewer when it is installed and a fresh Claude subagent otherwise. Use when the user asks to review their changes, the diff, or the work before committing or opening a PR.
argument-hint: "[--base <branch>]"
---

# Review

An independent reviewer reads the change: the agent that wrote the code never reviews it alone.

## 1. Pick the reviewer

Configured reviewer: `${user_config.reviewer}`. If that value is empty or still an unexpanded placeholder, use `auto`.

- `auto`: run `detect-codex.sh`, next to this file. It prints a path → Codex. It prints nothing → Claude.
- `codex`: Codex. If `detect-codex.sh` prints nothing, tell the user Codex is not installed and use Claude.
- `claude`: a Claude subagent.

State in one line which reviewer runs and why.

## 2. Pick the target

- No arguments: uncommitted changes (staged, unstaged and untracked).
- `--base <branch>`: the current branch's diff against `<branch>`.

No changes in the target → say so and stop.

## 3a. Codex

From the repository root, with stdin closed so it never waits for input:

```bash
"<codex path>" review --uncommitted < /dev/null > "<tmp dir>/codex-review.md" 2>&1
"<codex path>" review --base <branch> < /dev/null > "<tmp dir>/codex-review.md" 2>&1
```

A review can take several minutes: use a long timeout, then read the output file. When you are Codex yourself, still run `codex review` as a separate process: a fresh session is what makes the read independent.

## 3b. Claude subagent

Start a fresh general-purpose subagent. Its prompt holds only:

- how to get the diff (`git diff`, `git diff --cached`, untracked files, or `git diff <branch>...HEAD`);
- the project's review criteria, when AGENTS.md points to them;
- the report format from step 4.

Never pass your own opinion of the change: the point is a read that is not anchored on yours.

## 4. Report

Check every finding against the code before showing it. Drop what you cannot confirm and issues that predate the diff.

For each finding:

- 🔴 bug, 🟠 risk or 🟡 suggestion
- `file:line`
- the problem and why it matters
- the suggested fix

Say which reviewer ran. Change no code: ask the user which findings to fix.
