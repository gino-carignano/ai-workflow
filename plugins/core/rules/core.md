# ai-workflow core rules (v0.4)

These rules come from the ai-workflow plugin. They apply in every project; the project's AGENTS.md can override any of them.

## Code

- Comments explain why, never what: a non-obvious decision, a constraint, a workaround. Clear names carry the what. No comments tied to a task, ticket or spec: that context belongs in the spec, the pull request or the docs.
- Quality comes first: SOLID, DRY, small reusable units, a clean folder structure. A review finding whose fix would make the design worse is discussed with the user, not applied mechanically.
- Identifiers, commit messages and code comments are in English. User-facing text uses the product's language.
- The package manager is the one the lockfile belongs to (`pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn, `package-lock.json` → npm). Managers are never mixed.
- A functional change (new feature or behavior change, not a bug fix) ships its functional documentation in the same pull request.

## Testing

- Development is test-driven: red, green, refactor. A behavior change (new feature, bug fix) starts with a test that fails for the expected reason, and production code comes after it. A bug fix starts with a test that reproduces the bug. A refactor keeps the existing tests green. Configuration, docs and purely visual styling are exempt.

## Definition of done

- One set of quality criteria governs building and reviewing a change: the repository's review criteria (its `reviewCriteria` in `ai-workflow.json`, or what its AGENTS.md points to) plus the plugin's quality criteria file, named at the end of these rules. They are read before implementing and checked again before calling the work done, so a review confirms the work instead of discovering it.
- Before implementing an operation, its edge cases are listed: the states of the entities it touches, every role that reaches it (including roles with several permissions), the real shapes of its data, concurrent operations, and what the user sees while loading, on error and after a write. Each case becomes a spec scenario and a failing test, or is written down as not applicable with the reason.
- Before adding a helper, constant, label, hook or service, look for an existing one and reuse or extend it.
- Before a pull request, the whole branch goes through the `review` skill against its base, which applies the same criteria as the pull request review.

## Finding code

- When the project has a `.codegraph/` index, Codegraph (the `codegraph_explore` MCP tool, or `codegraph explore` in the shell) comes before grep or reading files.

## Git and GitHub

- Actions that publish or change shared state (commit, push, pull request, review, merge, issue edits) happen only after the user approves each one. Launching the `deliver` skill on a task is that approval, given up front, for the actions its documentation lists, only for that task and the issues, branches and pull requests it creates.
- Order of delivery: commit and push, then the user tests locally, then the pull request, only after the user confirms the local test went well. Inside `deliver`, the merge gate's evidence replaces the local test.
- A pull request description follows the repository's template (`.github/pull_request_template.md` or `.github/PULL_REQUEST_TEMPLATE/`) when there is one. The pull request is assigned to its author (`gh pr create --assignee @me`).

## Long-running work

- Background processes never wait for input: stdin closed (`< /dev/null`), non-interactive approvals, and the log checked right after starting them.

## Handoff

- Work stays resumable by another agent at any moment, since a session can end without warning (usage limits). After each step, the task is ticked in the OpenSpec change's `tasks.md` and the task brief's "Estado" section, when there is a brief, records what is done, the decisions taken and the next step.
