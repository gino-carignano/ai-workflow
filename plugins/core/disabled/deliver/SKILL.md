---
name: deliver
description: Deliver one refined task end to end without stopping, from its GitHub issue to pull requests with a merge-gate verdict (✅ listo para merge, or 👀 with exactly what a person must look at). Runs the brief (stops only if the task is not aligned with the functional source or has open questions), sub-issues and branches, the OpenSpec change checked by an independent critic, strict-TDD implementation, independent review and fixes, the pull request and the merge gate with evidence, in its own worktrees. One pull request per delivery unit: usually one per repository, or several stacked ones when the task splits a repository's work. One task at a time, units in series. Claude Code only (it runs on the Workflow tool). Use when the user says "comenzá con la 541", "entregá la 541", "deliver <task>" or asks to take a task to PRs on its own, or to resume a delivery that stopped.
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

1. **A durable copy of the script.** The Workflow tool only loads scripts from the working directory or the directories added to the session, and a session's scratchpad can be wiped overnight. Copy `<this skill's folder>/deliver.workflow.js` to `<root>/<briefs>/.deliver/deliver.workflow.js` (overwrite it on a new delivery, keep it while one is being resumed) and read it once so the tool can load it.
2. **Keep the machine awake.** A run takes hours and a sleeping machine pauses it. On macOS: `caffeinate -ims -t 43200 < /dev/null > /dev/null 2>&1 &` and keep its pid. The display may still turn off; a closed laptop on battery still sleeps, so say so when the user mentions leaving it.
3. Call the Workflow tool with:
   - `scriptPath`: the copy of step 1
   - `args`: `{ "task": "<repo>#<n>", "root": "<root>", "plugin": "<this skill's folder>/../..", "base": "<base>", "models": <deliver.models of the config, or {}> }`. `models.implement` (for example `sonnet`) runs the stages that carry out an approved plan (preparing a stacked branch, building, opening the pull request, fixing the gate's findings) on that model; brief, spec, critic, review and gate keep the session model.

To resume a run from this same session that stopped or was cancelled, pass `resumeFromRunId` with its run id (recorded in the lock) and the same `args`: the finished agents come from cache, up to the first call whose prompt or options changed. After the script or `models` changed, launch a new run instead: its brief stage finds what is already done and the run starts after it. From another session, launching it again is enough: the brief stage reads the brief's "Estado", the branches and the pull requests, and the script skips the stages already done.

Record the run id, the script copy and the caffeinate pid in the lock. Tell the user, in one short message, that the delivery is running, that `/workflows` shows its progress, and that you will report when it ends. Don't poll it.

## 3. When it ends

The workflow returns `{ outcome, stage, unit, reason, results }`. Each result is one delivery unit: its repository, issue, base, pull request and verdict.

1. Stop caffeinate (`kill <pid>`). Remove the lock, except on `blocked` or `interrupted`, so the resume is detected.
2. Update the brief's "Estado" with the outcome.
3. Send a push notification (load `PushNotification` with ToolSearch when it is deferred) in one line: the task and the outcome.
4. Report to the user:
   - **delivered**: each pull request with its link and verdict. ✅: ready to merge. 👀: the reasons and what to look at, and that `/core:pr-review <repo>#<pr> --signoff "<reason>"` closes it after looking. The findings left as discussed, if any.
   - **resolved**: the work is already done; the pull requests, commits and tests that prove it, and that the issue can be closed (ask before closing it).
   - **interrupted**: an agent stopped without a result. The task notification's failures say why. A usage limit, the machine going to sleep or a transient API error is a pause, not a problem with the work: say when the limit resets, and resume with `resumeFromRunId` (step 2) once it does, or right away for the other two. Any other cause, report it as blocked.
   - **blocked**: the stage, the unit, the reason, and what has to happen for it to go on (for a brief that is not aligned: the drafted message for whoever owns the functional source). Resuming is `/core:deliver <task>` again once it is settled.

## When it stops

- The task is already done: merged pull requests, commits or tests already cover its acceptance criteria. Open issues are often already resolved.
- The brief is not aligned with the functional source, or has open questions. This is the only point where definitions are settled: once a task is aligned, anything undefined that shows up later stops it as out of scope, not as a question.
- The work goes beyond the task: another module, a migration the task doesn't call for, a contract change the story doesn't ask for.
- The spec critic still rejects the change after 4 corrections.
- The spec critic finds a behavior that no source defines (the functional source, a decision in the brief, or how the code already does it): the user decides it, never the agents. Record the decision in the brief and resume.
- A RED that doesn't fail for the expected reason, or a GREEN that doesn't pass, after 3 attempts on the same task.
- The review isn't clean after 3 rounds, or the merge gate is still ❌ after 2 fix rounds.
- Something forbidden would be needed.
- An agent dies (usage limit, the machine sleeps, an API error): the run is interrupted, never passed, and resumes from the cache.

## Cleanup

Worktrees stay in `<root>/.worktrees/` while their pull request is open, so the gate's follow-ups and fixes reuse them. After the merge, `git -C <repo path> worktree remove <worktree>`; offer it when the user says a pull request was merged.
