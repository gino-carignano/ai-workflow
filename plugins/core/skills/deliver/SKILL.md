---
name: deliver
description: Deliver one refined task end to end without stopping, from its GitHub issue to pull requests with a merge-gate verdict (✅ listo para merge, or 👀 with exactly what a person must look at). Runs the brief (stops only if the task is not aligned with the functional source or has open questions), sub-issues and branches, the OpenSpec change checked by an independent critic, strict-TDD implementation, independent review and fixes, the pull request and the merge gate with evidence, in its own worktrees. One task at a time; repositories in series. Claude Code only (it runs on the Workflow tool). Use when the user says "comenzá con la 541", "entregá la 541", "deliver <task>" or asks to take a task to PRs on its own, or to resume a delivery that stopped.
argument-hint: "<repo>#<n> | <issue URL> | <n>"
---

# Deliver

The user gives a refined task and gets back pull requests with their merge-gate verdict. Everything in between runs on its own; the only stops are the exceptions in "When it stops".

## What launching it authorizes

Invoking this skill on a task is the user's explicit authorization, given up front, for these actions, **only for that task and only on the issues, branches and pull requests deliver creates for it**:

- create the task's sub-issues, link them to the story and move them on the project board;
- create the task's branches and worktrees;
- commit and push on those branches;
- open the pull requests, edit their description, post their review and the merge-gate verdict (label and commit status).

Still forbidden, as always: pushing to the base or default branch, merging, approving on GitHub, closing issues, scripts against shared databases, editing the functional source, touching branches or pull requests deliver did not create, force-pushing published commits, `--no-verify`, and disabling or skipping tests or hooks.

In delivery mode the merge gate's evidence replaces the user's local test before the pull request. The user can still test before merging.

## 1. Resolve and check

```bash
python3 -I <this skill's folder>/../../scripts/aiw_config.py
```

- Resolve the task like `task` does (`<repo>#<n>`, a URL, or a bare number looked up in every repository; several matches → ask).
- **One delivery at a time.** If `<root>/<briefs>/.deliver.lock` exists, read it: when its task is this one, this is a resume (step 2 continues it); when it is another, say which task is running and stop. Otherwise write the lock with the task and the start time.
- The base branch is the gate's `baseBranches[0]` in the config, else `develop` if the repository has it, else the default branch.

## 2. Launch the workflow

Call the Workflow tool with:

- `scriptPath`: `<this skill's folder>/deliver.workflow.js`
- `args`: `{ "task": "<repo>#<n>", "root": "<root>", "plugin": "<this skill's folder>/../..", "base": "<base>" }`

To resume a run from this same session that stopped or was cancelled, pass `resumeFromRunId` with its run id (recorded in the lock). From another session, launching it again is enough: the brief stage reads the brief's "Estado", the branches and the pull requests and the script skips the stages already done.

Record the run id in the lock. Tell the user, in one short message, that the delivery is running, that `/workflows` shows its progress, and that you will report when it ends. Don't poll it.

## 3. When it ends

The workflow returns `{ outcome, stage, repo, reason, results }`.

1. Remove the lock (keep it if `outcome` is `blocked`, so the resume is detected).
2. Update the brief's "Estado" with the outcome.
3. Send a push notification (load `PushNotification` with ToolSearch when it is deferred) in one line: the task and the outcome.
4. Report to the user:
   - **delivered**: each pull request with its link and verdict. ✅: ready to merge. 👀: the reasons and what to look at, and that `/core:pr-review <repo>#<pr> --signoff "<reason>"` closes it after looking. The findings left as discussed, if any.
   - **resolved**: the work is already done; the pull requests, commits and tests that prove it, and that the issue can be closed (ask before closing it).
   - **blocked**: the stage, the repository, the reason, and what has to happen for it to go on (for a brief that is not aligned: the drafted message for whoever owns the functional source). Resuming is `/core:deliver <task>` again once it is settled.

## When it stops

- The task is already done: merged pull requests, commits or tests already cover its acceptance criteria. Open issues are often already resolved.
- The brief is not aligned with the functional source, or has open questions. This is the only point where definitions are settled: once a task is aligned, anything undefined that shows up later stops it as out of scope, not as a question.
- The work goes beyond the task: another module, a migration the task doesn't call for, a contract change the story doesn't ask for.
- The spec critic rejects the change after 2 corrections.
- A RED that doesn't fail for the expected reason, or a GREEN that doesn't pass, after 3 attempts on the same task.
- The review isn't clean after 3 rounds, or the merge gate is still ❌ after 2 fix rounds.
- Something forbidden would be needed.
- An agent dies: it never counts as a pass.

## Cleanup

Worktrees stay in `<root>/.worktrees/` while their pull request is open, so the gate's follow-ups and fixes reuse them. After the merge, `git -C <repo path> worktree remove <worktree>`; offer it when the user says a pull request was merged.
