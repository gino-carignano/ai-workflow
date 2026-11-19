---
name: review
description: Independent review of the local changes (uncommitted, or against a base branch) before a commit or pull request, and optionally fixing the findings the user approves, each with a regression test first. Uses Codex as the reviewer and fixer when it is installed and a fresh Claude subagent otherwise. Use when the user asks to review their changes, the diff, or the work before committing or opening a PR, or to fix review findings.
argument-hint: "[--base <branch>]"
---

# Review

An independent reviewer reads the change: the agent that wrote the code never reviews it alone. The review reports first; fixes happen only for the findings the user approves.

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

## 3. Review

What the review looks for, most important first: bugs and edge cases, security and permissions, broken contracts between modules or with an API, a behavior change with no test covering it (🟠 at least, since development is test-driven), weak tests, and design problems (SOLID, DRY, misplaced responsibilities). The project's own review criteria, when its AGENTS.md points to them, add to this list.

**Security.** When the diff touches authentication, permissions, tenant or sala isolation, secrets, untrusted input parsing, or file and command execution, the reviewer also applies the `security-audit` skill to those files in its **guidance mode**: no full audit, no output files. Say so in the reviewer's prompt. Skip it when the security option is `off` (configured: `${user_config.security}`) or the skill is not installed; `security-skill.sh status`, in the plugin's `scripts` folder, tells which.

Report everything in one pass, suggestions included: a later round only looks at what changed, so a finding left out now comes back as a new one. A weak test includes an assertion that would pass with a broken implementation (for example, one that compares a generic exception message instead of the real error text and field).

### Codex

From the repository root, with stdin closed so it never waits for input:

```bash
"<codex path>" review --uncommitted < /dev/null > "<tmp dir>/codex-review.md" 2>&1
"<codex path>" review --base <branch> < /dev/null > "<tmp dir>/codex-review.md" 2>&1
```

A review can take several minutes: use a long timeout, then read the output file. When you are Codex yourself, still run `codex review` as a separate process: a fresh session is what makes the read independent.

### Claude subagent

Start a fresh general-purpose subagent. Its prompt holds only:

- how to get the diff (`git diff`, `git diff --cached`, untracked files, or `git diff <branch>...HEAD`);
- what the review looks for (above) and the project's criteria, if any;
- to return the raw findings only (severity, `file:line`, problem, why it matters, suggested fix), with no recommendation of which to fix and no message addressed to the user.

Never pass your own opinion of the change: the point is a read that is not anchored on yours. The subagent's findings are input for step 4, not the report itself.

## 4. Report

You write this report, whoever reviewed. Check every finding against the code before showing it. Drop what you cannot confirm and issues that predate the diff. Weigh each finding on its merit: one whose fix would make the design worse is shown with that reasoning, as a point to discuss.

For each finding, numbered:

- 🔴 bug, 🟠 risk or 🟡 suggestion
- `file:line`
- the problem and why it matters
- the suggested fix

Say which reviewer ran. Change no code yet: ask the user which findings to fix (for example "1 y 3", "todos los 🔴").

## 5. Fix the approved findings

Only the findings the user approved. A finding that changes behavior gets a regression test first: write it, run it, and confirm it fails for the expected reason; then fix and confirm it passes. A finding that does not change behavior (naming, structure, docs) is fixed directly. Then run the focused tests and the project's checks (lint, types) for the files touched.

A fix is a change too, and it must not leave work for the next round. Before calling a fix done:

- **Its impact:** when the fix changes behavior (the order of validations, a message or its field, who is accepted or rejected, a state), check who else goes through that path: other roles and users, other callers, other states. Decide the behavior for each one and cover the ones that changed with a test.
- **The contract:** update the spec scenarios, the endpoint docs and the notes for other teams that describe that behavior, in the same fix.
- **The fix's own diff:** review it with the same criteria as step 3 before reporting. Report a problem the fix introduced now; don't leave it for the next review.

- **Codex reviewed:** Codex fixes too, in the background, with a prompt holding the approved findings exactly as reported, the test-first rule and the three checks above, and "do not commit, push or open pull requests":

  ```bash
  "<codex path>" exec -C <repo root> -s workspace-write -c approval_policy="never" -o "<tmp dir>/codex-fix.md" - < "<tmp dir>/codex-fix-prompt.md" > "<tmp dir>/codex-fix.log" 2>&1
  ```

  Add `--skip-git-repo-check` when the root is not a git repository, and `-c sandbox_workspace_write.network_access=true` when the tests need the network (a local database, for example). Check the log a few seconds after starting to confirm it is working, then wait for it to finish.
- **Claude reviewed:** you fix them yourself, following the same test-first rule.

Then read the resulting diff yourself and report: what was fixed, the tests added, the checks that ran and their result. Only claim a check passed when you saw it pass. Nothing is committed: commit and push follow the usual approval.
