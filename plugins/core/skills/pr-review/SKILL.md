---
name: pr-review
description: Review a pull request of any of the project's repositories against its linked task (GitHub issue and parent story, with acceptance criteria), its OpenSpec change or spec, the repository's review criteria and the project's functional source, then show graded findings (🔴/🟠/🟡) and, only after explicit confirmation, post them to GitHub as a COMMENT review. Reports the impact of contract changes on the project's other repositories. When the PR already has an AI review, it runs an incremental follow-up; when the PR's author runs it, it drafts the author's reply to that review instead. Approving or merging happens only when the user explicitly asks. Use when the user asks to review, re-review, approve or merge a PR, check a PR against its issue or spec, or leave review comments on it, or when the author asks to answer a review of their PR.
argument-hint: "<repo>#<pr> | <pr URL> | <pr> [--task <repo>#<n>] [--full] [--verify] [--comment] [--reply]"
---

# PR Review

## Invocation

```
/pr-review <repo>#<N> | <PR URL> | <N> [--task <repo>#<n> | <issue URL>] [--full] [--verify] [--comment] [--reply]
```

- `--task`: the linked task, when the PR doesn't reference it. It takes precedence over step 2.
- `--full`: a complete review even when a previous AI review exists (see "Follow-up mode").
- `--verify`: run build, lint and the related tests on the PR head in a temporary worktree (step 5).
- `--comment`: post to GitHub after confirmation. Without it, the review is a local preview only.
- `--reply`: answer the previous AI review as the PR's author (see "Author reply mode"), even when the GitHub user running it is not the author.

## 0. Load the project and resolve the PR

```bash
python3 -I <this skill's folder>/../../scripts/aiw_config.py
```

It gives `root`, the GitHub `owner`, the `repos` (each with its local `path` and its `reviewCriteria` files), the `branchIssue` patterns, `github.storyRepo`, `github.project` and `functionalCheck`.

Which repository the PR belongs to (numbers repeat across repositories; within one repository an issue and a PR never share a number):

| Input | PR |
|---|---|
| `<repo>#<N>` or a PR URL | that one |
| `<N>` inside one of the project's repositories | that repository's |
| `<N>` elsewhere (a workspace with several repositories) | look it up in every repository of the config. One match → that one. Several → show their titles and ask. Never pick silently |
| nothing | `gh pr list -R <owner>/<repo> --state open` for each repository, and ask which |

Every `gh` call names the repository (`-R <owner>/<repo>`, `repos/<owner>/<repo>/…`), so the skill works from any folder. Below, `<repo>` is the PR's repository and `<path>` its local folder.

## Shared criteria

This review uses the same criteria and procedure as `review` and as development itself, from the plugin's `references` folder (`<this skill's folder>/../../references/`). Read both before step 1:

- `quality-criteria.md`: what is checked, severity and budget, the finding format, later rounds.
- `review-procedure.md`: picking and running the reviewer.
- `review-templates.md`: what is posted in each moment (review, author reply, follow-up) and the local preview, word for word.

Options: reviewer `${user_config.reviewer}`, security `${user_config.security}`. An empty value or an unexpanded placeholder means `auto`.

What this review adds to `review` is only what a local review cannot see: the task's acceptance criteria, the functional source, the impact on the project's other repositories and CI.

## Hard rules

- Never post anything without showing the findings first and getting an explicit "sí" / "yes", even when `--comment` was passed.
- Post as `COMMENT`. Never approve, request changes or merge on your own initiative: see "Approve and merge".
- Read-only on the repositories: do not edit files, stage, commit, switch branches or check out the PR in the user's working tree. Do not move project cards.
- Leave no traces. Read PR code with `gh pr diff` / `gh api`. If a step creates a worktree, a local branch or a ref (`--verify`, a `git fetch origin pull/<N>/head:…`), remove it at the end (`git worktree remove`, `git branch -D`, `git update-ref -d`), after checking the worktree has no changes of its own, and tell the user what you removed.
- Findings are anchored to changed lines, verified by reading the code, and follow `quality-criteria.md` sections 4 and 5: severity and budget (at most three 🟡), the complete fix and its impact, one finding per root cause.
- Quality over rules: a criterion whose fix would make the design worse is raised as a point to discuss, not as a defect.

## Steps

### 1. Load the PR

```bash
gh pr view <N> -R <owner>/<repo> --json number,title,body,state,isDraft,author,headRefName,baseRefName,headRefOid,files,closingIssuesReferences,url
gh pr diff <N> -R <owner>/<repo>
```

Stop if the PR is closed or merged. If it is a draft, ask whether to continue.

Read the repository's review criteria: the `reviewCriteria` files of `<repo>` (relative to `<path>`), or the files its `AGENTS.md` points to. They add the project's checklist, what not to comment and the comment templates to `quality-criteria.md`. When they define a severity scale, the budget and the finding format of `quality-criteria.md` still apply. When they bring no comment templates, use `review-templates.md`.

Check for a previous AI review (its summary ends with "Revisión asistida por IA"):

```bash
gh api repos/<owner>/<repo>/pulls/<N>/reviews \
  --jq '[.[] | select(.body | contains("Revisión asistida por IA"))] | last | {id, commit_id, submitted_at}'
```

If there is one, pick the mode:

- `--reply`, or the GitHub user running this (`gh api user --jq .login`) is the PR's author → **Author reply mode**.
- Otherwise, unless `--full` was passed → **Follow-up mode**. Steps 2 and 3 still apply: the task and the spec don't change between commits.

### 2. Find the task and its acceptance criteria

Resolve the linked issue in this order and stop at the first hit:

0. `--task`.
1. `closingIssuesReferences`, and explicit references in the PR body (`owner/repo#123`, `#123`, issue URLs).
2. The branch, with the project's `branchIssue` patterns: the first pattern that matches gives the number, and its `repo` (or the PR's repository when the pattern names none).
3. Nothing: search the project's repositories with keywords from the PR title, show up to 3 candidates and **ask** which one is the task, or whether there is none.

```bash
gh search issues "<keywords>" --repo <owner>/<repo1> --repo <owner>/<repo2> --limit 5 --json repository,number,title,state
gh issue view <n> -R <owner>/<task repo> --json number,title,body,labels,state,url
```

Project board status, when the config has `github.project` (needs the `read:project` scope; skip it if it fails):

```bash
gh project item-list <project> --owner <owner> --limit 1000 --format json \
  --jq '.items[] | select(.content.number==<n> and (.content.repository|endswith("/<task repo>"))) | {status, title}'
```

**Walk up to the user story.** A task is usually a sub-issue of a story (in `github.storyRepo` when the project has one). The story holds the description and the acceptance criteria. Fetch the parent, its sibling tasks and the parent's own parent:

```bash
gh api graphql -F owner=<owner> -F repo=<task repo> -F n=<n> -f query='
query($owner:String!,$repo:String!,$n:Int!){ repository(owner:$owner,name:$repo){ issue(number:$n){
  number title body
  parent { number title body repository { nameWithOwner }
    parent { number title }
    subIssues(first:20){ nodes { number title state repository { name } } } } } } }'
```

Then collect the criteria:

- The task's own acceptance criteria, and the story's.
- Classify each story criterion: **this PR** or **another task**, identified from the sibling titles and repositories.
- The story's notes, "out of scope" or "future story" items are **explicit non-goals**: never raise a finding for them.
- The API contract, when the PR uses or changes one: the sources the project's `AGENTS.md` names (endpoint docs, notes for other teams, the sibling task), confirmed against the owner's code. When the sources disagree, the code wins.

If neither the task nor its story has criteria, or no issue is found, record that. Never invent criteria.

### 3. Find the expected behavior

Use whichever exist:

- An OpenSpec change folder in the PR files (`openspec/changes/<id>/`): its proposal, delta specs, design and tasks. Its tasks should follow test-first (red, green, refactor).
- `openspec/specs/<capability>/spec.md` for the touched capabilities.
- The project documentation its `AGENTS.md` points to for that module.

**Functional check**, when the config names a `functionalCheck` skill: run its code-review procedure on the task and the diff. It outranks specs and docs on behavior.

### 3b. Impact on the project's other repositories

Only when the config lists more than one repository. For every route, request or response shape, event or shared type the PR changes, look for its use in the other repositories: Codegraph or `grep -rn` in their local `path`, or `gh search code "<route>" --repo <owner>/<other>`. Record which modules or screens depend on it. A contract change something depends on, with no note in the PR, spec or docs, is a finding. If nothing uses it, say so in the summary.

### 4. Code pass

Follow `review-procedure.md`, with the PR's diff as the change (`gh pr diff <N> -R <owner>/<repo>`, not the local working tree) and the criteria files of `<repo>` with absolute paths. Run the reviewer from `<path>` so it can read the surrounding code; it reads the PR's code through the diff, and the base version of everything else.

Its output is candidate findings: verify and complete them as the procedure says.

### 5. Project checklist and verification

Go through every section of the criteria against the diff: acceptance criteria, spec scenarios, the repository's rules, tests (a behavior change with no test is a finding, since development is test-driven; regression tests for fixes; no new `.only` / `.skip`), and docs and spec updates (functional docs ship with functional changes).

Mark each acceptance criterion: ✅ met · ❌ not met · ❓ can't verify from the code · ↗ out of scope (name the task). Only ❌ on criteria in scope can become findings.

Read CI first: `gh pr checks <N> -R <owner>/<repo>`. Verify locally only when CI is missing or failing:

- If the current branch of `<path>` equals `headRefName`, run the checks in place.
- Otherwise, with `--verify`, in a temporary worktree outside the repository:

  ```bash
  git -C <path> fetch origin pull/<N>/head:pr-review-<N>
  git -C <path> worktree add <scratch dir>/<repo>-pr-<N> pr-review-<N>
  ```

  If the PR doesn't touch the manifest or lockfile, link the installed dependencies instead of reinstalling.
- Otherwise, note in the summary that local verification did not run.

Run the repository's own scripts (build, lint, tests related to the changed files) with its package manager, and report only what the PR introduces.

### 6. Consolidate

- Merge the candidates from steps 3 to 5, and merge those with the same root cause into one finding.
- Apply the repository's "what not to comment" and `quality-criteria.md` section 4: what is never a finding, and at most three 🟡, the ones with the largest payoff.
- Skip findings already raised: `gh api repos/<owner>/<repo>/pulls/<N>/comments --paginate --jq '.[] | {path, line, body}'`.
- Each finding follows `quality-criteria.md` section 5. For 🔴 and 🟠, the fix's impact includes the other repositories (step 3b): a fix that changes a contract names the screens or modules it reaches.

### 7. Preview

Show exactly what would be posted, rendered with the templates: the review summary, then each inline finding under its `file:line`, then one line with what gets posted (N inline comments plus one summary review).

With `--comment`, end by asking "¿Publico esta revisión en <repo>#<N>?". Without it, say it can be rerun with `--comment`.

### 8. Post (only after confirmation)

One review: 🔴 and 🟠 as inline comments (template B), and the summary with the 🟡 suggestions as the body (template A). Write the JSON to a temp file:

```bash
gh api repos/<owner>/<repo>/pulls/<N>/reviews --method POST --input <file.json>
```

```json
{
  "commit_id": "<headRefOid>",
  "event": "COMMENT",
  "body": "<summary markdown>",
  "comments": [{ "path": "src/…", "line": 42, "side": "RIGHT", "body": "<inline markdown>" }]
}
```

`line` must fall inside a diff hunk of the new file. When GitHub rejects a comment with a 422, move that finding into the summary under "Hallazgos fuera del diff" and retry without it. Then print the review URL.

## Approve and merge

Only when the user explicitly asks for it on **this** PR. Approving doesn't authorize merging: confirm each one separately.

1. Before approving, say whether the review has open 🔴 findings or ❌ criteria in scope, and ask whether to approve anyway.
2. `gh pr review <N> -R <owner>/<repo> --approve --body "<short reason>"`
3. Before merging: `gh pr view <N> -R <owner>/<repo> --json mergeable,mergeStateStatus,baseRefName,reviewDecision`. Stop if it is not `MERGEABLE` or the base is not the one the user expects.
4. Merge with the method the repository's history uses (`--merge`, `--squash` or `--rebase`; ask if unsure), keeping the branch unless the user asks to delete it.
5. Report the merge commit, and that the local base branch needs a pull.

## Follow-up mode

When the PR already has an AI review and new commits came after it: tell the author what was fixed, what is still pending and what is new, without repeating the first review.

### F1. Incremental or full

```bash
gh api repos/<owner>/<repo>/compare/<previous commit_id>...<headRefOid> \
  --jq '{status, ahead_by, behind_by, merges: ([.commits[] | select((.parents|length) > 1)] | length), files: [.files[].filename]}'
```

| Result | Mode |
|---|---|
| `identical` | Nothing new: say so and stop |
| `ahead`, no merge commits | **Incremental**: only what changed since the previous review |
| `diverged`, 404 (force-push or rebase), or merge commits | **Full review** (steps 3b to 7), plus F2 |

### F2. Follow up every previous finding

```bash
gh api repos/<owner>/<repo>/pulls/<N>/reviews/<review id>/comments --jq '.[] | {id, path, original_line, body}'
gh api repos/<owner>/<repo>/pulls/<N>/comments --paginate --jq '.[] | select(.in_reply_to_id) | {in_reply_to_id, user: .user.login, body}'
```

The author's reply comment on the PR conversation, when there is one after the previous review (template D; it may also be written by hand):

```bash
gh api repos/<owner>/<repo>/issues/<N>/comments --paginate \
  --jq '.[] | select(.created_at > "<previous review submitted_at>") | {user: .user.login, created_at, body}'
```

AI comments carry `🤖 Generado por IA` or belong to a review with the AI footer; anything else in the threads was written by a person, and an AI reply posted by the author speaks for the author. Treat the reasons in the author's reply comment like thread replies. Include the previous summary's ❌/◐ criteria. For each finding, read the code at the head commit and mark it:

- ✅ **Resuelto**: fixed (name the commit).
- ◐ **Parcial**: say what's missing.
- ❌ **Pendiente**: unchanged.
- 💬 **Respondido**: the author replied. If the argument holds (intentional, out of scope, already covered), accept it and close the point. Never re-raise a finding the author convincingly rejected.

### F3. Review only what's new

Steps 4 and 5 on the incremental changes, as a later round (`quality-criteria.md` section 6, which the reviewer prompt names):

- New findings only on lines the new commits added or changed, and only 🔴 or 🟠. A new 🟡 only when a fix introduced it.
- A fix that broke something its impact should have covered is that finding, ◐ partly fixed, not a new one.
- A problem on lines the previous review already saw is not a new finding. If it is 🔴, mention it once in the summary as missed by the previous review.
- Re-evaluate the acceptance criteria. Don't comment again on a line already tracked in F2.

### F4. Preview

Exactly what would be posted, rendered with the templates: the follow-up summary (template E), the thread replies (template C), the new inline findings (template B), then one line with what gets posted (N thread replies, M new inline comments, one follow-up review). With `--comment`, ask "¿Publico el seguimiento en <repo>#<N>?" and wait for a yes.

### F5. Post (only after confirmation)

1. One reply per previous finding that changed status (template C):

   ```bash
   gh api repos/<owner>/<repo>/pulls/<N>/comments/<comment id>/replies --method POST -f body='<reply>'
   ```

   Don't reply to an unchanged ❌ more than once across follow-ups.
2. One follow-up review (`COMMENT`, `commit_id` = current head) with the summary (template E) and the new 🔴/🟠 inline (template B).
3. Don't resolve threads unless the user asks.

## Author reply mode

The PR's author has fixed what they chose to and pushed. This mode writes their answer to the previous AI review: a reply in each finding's thread and one comment on the PR. It never changes code: fixing is the author's work, or the `review` skill's. Steps 2 to 6 don't run.

### R1. Check the branch is pushed

If `<path>` is on `headRefName` and has uncommitted changes or commits the remote doesn't have, say so and ask whether to continue: the replies name commits of the PR, so they must already be on GitHub.

### R2. Status of each previous finding

Collect the previous findings as F2 does (the review's inline comments, its summary's 🟡 suggestions and its ❌ criteria, and the replies already in the threads). Read the commits since the previous review (`gh api repos/<owner>/<repo>/compare/<previous commit_id>...<headRefOid>`) and the code at the head, and propose a status for each:

- ✅ fixed, with the commit that fixed it and the test that covers it, if there is one.
- ◐ partly fixed: say what is missing.
- Unchanged: **ask the author**, in one list, whether each is still pending or not changed on purpose and why. Never invent a reason.

A fix that doesn't hold (the case the finding described still fails, or the test doesn't cover it) is ◐, not ✅: tell the author before drafting.

### R3. Preview

Exactly what would be posted, rendered with the templates: the thread replies (template C, from the author's side) and the reply comment (template D), then one line with what gets posted (N thread replies plus one PR comment). With `--comment`, ask "¿Publico la respuesta en <repo>#<N>?" and wait for a yes.

### R4. Post (only after confirmation)

1. One reply per previous finding, in its thread:

   ```bash
   gh api repos/<owner>/<repo>/pulls/<N>/comments/<comment id>/replies --method POST -f body='<reply>'
   ```

   A 🟡 suggestion or a criterion from the summary has no thread: it is only in the reply comment's table.
2. The reply comment, from a temp file: `gh pr comment <N> -R <owner>/<repo> --body-file <file.md>`.
3. Don't resolve threads: the reviewer closes them in the follow-up. Print the comment's URL.
