---
name: review
description: Independent review of the local changes (uncommitted, or the whole branch against its base) before a commit or pull request, with the same criteria and procedure as pr-review, and optionally fixing the findings the user approves, each with a regression test first. Uses Codex as the reviewer and fixer when it is installed and a fresh Claude subagent otherwise. Use when the user asks to review their changes, the diff, or the work before committing or opening a PR, or to fix review findings.
argument-hint: "[--base <branch>] [--auto]"
---

# Review

An independent reviewer reads the change with the same criteria and procedure `pr-review` uses later, so a change that comes out of here clean reaches the pull request review with nothing left to find in its code. The review reports first; fixes happen only for the findings the user approves.

Read both files before starting, from the plugin's `references` folder (`<this skill's folder>/../../references/`):

- `quality-criteria.md`: what is checked, severity and budget, the finding format, later rounds.
- `review-procedure.md`: picking and running the reviewer.

Options: reviewer `${user_config.reviewer}`, security `${user_config.security}`. An empty value or an unexpanded placeholder means `auto`.

## 1. Target

- No arguments: uncommitted changes (staged, unstaged and untracked).
- `--base <branch>`: the whole branch against `<branch>` (`git diff <branch>...HEAD` plus uncommitted changes). Use it before a pull request: it is the same change `pr-review` will see.
- `--auto`: for the `deliver` orchestrator. Step 4 doesn't ask: step 5 fixes every 🔴 and 🟠, and the 🟡 whose fix doesn't make the design worse. A finding whose fix would make the design worse, or that exceeds the task (`quality-criteria.md` section 5), is not fixed: record it in the brief's "Estado" as discussed, with the reason, so the merge gate shows it to a person.

No changes in the target → say so and stop.

The repository's review criteria: `python3 -I <this skill's folder>/../../scripts/aiw_config.py` gives each repository's `reviewCriteria`; without a config, use the files the repository's `AGENTS.md` points to.

**Later round.** If this conversation already reviewed this change, or the task brief's "Estado" records a review with its commit, this is a later round: give the reviewer only what changed since then and apply `quality-criteria.md` section 6.

## 2. Review

Follow `review-procedure.md`: pick the reviewer, write the prompt with the diff commands of the target and the criteria files, run it, and turn the candidates into findings.

## 3. Check against the task brief

The brief already holds what the task must do (acceptance criteria, the functional check, the edge cases), so this step reads it instead of going back to the issue or the functional source. Find it: the issue number from the current branch with the config's `branchIssue` patterns, then `<root>/<briefs>/<repo>-<n>.md`. No brief → say so in the report and skip this step.

Yourself, not the reviewer:

- Each acceptance criterion of the brief: ✅ met · ❌ not met · ❓ can't verify from the code · ↗ belongs to another task or repository. A ❌ in scope is a 🔴.
- Each row of "Casos borde": a test in the change that covers it, or its "no aplica". A row with neither is a 🟠.

## 4. Report

Numbered findings in the format of `quality-criteria.md` section 5: 🔴 and 🟠 with the complete fix and its impact, then at most three 🟡. Then the brief check: the criteria with their marks and the uncovered edge cases. In a later round, first the status of each previous finding. Say which reviewer ran.

Change no code yet: ask the user which findings to fix (for example "1 y 3", "todos los 🔴"). With `--auto`, go on to step 5 with the findings `--auto` selects.

## 5. Fix the approved findings

Only the findings the user approved, each with its complete fix and the impact the report gave:

- A finding that changes behavior gets a regression test first: write it, run it, confirm it fails for the expected reason; then fix it and confirm it passes. Cover with tests every caller, role or state the impact said changes.
- A finding that does not change behavior (naming, structure, docs) is fixed directly.
- Update the specs, endpoint docs and notes for other teams the impact listed, in the same fix.
- Check the fix's own diff against `quality-criteria.md` before reporting. A problem the fix introduced is reported now, not left for the next round.
- Run the focused tests and the project's checks (lint, types) for the files touched.

Who fixes:

- **Codex reviewed:** Codex fixes too, in the background, with a prompt holding the approved findings exactly as reported, the path of `quality-criteria.md`, the rules above and "do not commit, push or open pull requests":

  ```bash
  "<codex path>" exec -C <repo root> -s workspace-write -c approval_policy="never" -m "<model>" -o "<tmp dir>/codex-fix.md" - < "<tmp dir>/codex-fix-prompt.md" > "<tmp dir>/codex-fix.log" 2>&1
  ```

  The model is `models.codex` from `scripts/complexity.py <repo>` fed with the diff of the files the approved findings touch: a fix in concurrency, transactions, permissions or a migration gets the deep model, any other fix the standard one. Leave `-m` out when it is null.

  Add `--skip-git-repo-check` when the root is not a git repository, and `-c sandbox_workspace_write.network_access=true` when the tests need the network (a local database, for example). Check the log a few seconds after starting, then wait for it to finish.
- **Claude reviewed:** you fix them yourself, with the same rules.

Then read the resulting diff yourself and report: what was fixed, the tests added, the checks that ran and their result. Only claim a check passed when you saw it pass. When there is a task brief, record in its "Estado" the review, its commit and the findings left open. Nothing is committed: commit and push follow the usual approval. With `--auto`, the orchestrator commits.
