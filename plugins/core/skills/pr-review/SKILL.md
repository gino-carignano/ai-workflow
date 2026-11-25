---
name: pr-review
description: Review a pull request of any of the project's repositories against its linked task (GitHub issue and parent story, with acceptance criteria), its OpenSpec change or spec, the repository's review criteria and the project's functional source, verifies the head commit in a clean worktree, gathers evidence (screenshots, endpoint calls) and gives a merge-gate verdict (✅ listo para merge, 👀 revisión humana, ❌ cambios pedidos). Shows graded findings (🔴/🟠/🟡) and the verdict and, only after explicit confirmation, posts them as a COMMENT review plus a verdict label and commit status. Reports the impact of contract changes on the project's other repositories. When the PR already has an AI review, it runs an incremental follow-up. Merging happens only when the user explicitly asks. Use when the user asks to review, re-review, approve, sign off or merge a PR, check a PR against its issue or spec, check whether a PR is ready to merge, or leave review comments on it.
argument-hint: "<repo>#<pr> | <pr URL> | <pr> [--task <repo>#<n>] [--full] [--no-gate] [--comment] [--auto] [--signoff \"<reason>\"]"
---

# PR Review

## Invocation

```
/pr-review <repo>#<N> | <PR URL> | <N> [--task <repo>#<n> | <issue URL>] [--full] [--no-gate] [--comment] [--auto] [--signoff "<reason>"]
```

- `--task`: the linked task, when the PR doesn't reference it. It takes precedence over step 2.
- `--full`: a complete review even when a previous AI review exists (see "Follow-up mode").
- `--no-gate`: skip the verification, the evidence and the verdict (steps 5b, 5c and 6b): a code review only, with no label or status. `--verify` is the old name of the default and is accepted.
- `--comment`: post to GitHub after confirmation. Without it, the review is a local preview only.
- `--auto`: for the `deliver` orchestrator. Implies `--comment` and posts without asking (step 8 and F5), only on a PR that `deliver` opened for the task in course: its branch is the one the task brief's "Estado" records and its author is the authenticated user. Any other PR: refuse and say why. The gate always runs with `--auto`.
- `--signoff "<reason>"`: turn a 👀 verdict into ✅ after a person looked at it (see "Human sign-off"). No review runs.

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
- `merge-gate.md`: the conditions for each verdict, the evidence and the sign-off.

Options: reviewer `${user_config.reviewer}`, security `${user_config.security}`. An empty value or an unexpanded placeholder means `auto`.

What this review adds to `review` is what a local review cannot see: the task's acceptance criteria, the functional source, the impact on the project's other repositories, the verification and evidence on the head commit, and the merge-gate verdict.

The gate helper is `<this skill's folder>/../../scripts/merge_gate.py` (below, `merge_gate.py`), run with `python3 -I`.

## Hard rules

- Never post anything without showing the findings first and getting an explicit "sí" / "yes", even when `--comment` was passed. The only exception is `--auto`, on the PRs it accepts.
- Post as `COMMENT`. The verdict goes out as a label and a commit status (`merge-gate.md`), never as a GitHub approval or request for changes, except an `APPROVE` when the repository's `gate.approve` is `github`. Never merge on your own initiative: see "Approve and merge".
- The verdict follows `merge-gate.md` to the letter: never a ✅ with a blocking condition failing or a 👀 reason present, never a check counted as passed when it did not run.
- Read-only on the repositories: do not edit files, stage, commit, switch branches or check out the PR in the user's working tree. Do not move project cards.
- Leave no traces. Read PR code with `gh pr diff` / `gh api`. If a step creates a worktree, a local branch or a ref (steps 5b and 5c, a `git fetch origin pull/<N>/head:…`), remove it at the end (`git worktree remove`, `git branch -D`, `git update-ref -d`), after checking the worktree has no changes of its own, and tell the user what you removed.
- Findings are anchored to changed lines, verified by reading the code, and follow `quality-criteria.md` sections 4 and 5: severity and budget (at most three 🟡), the complete fix and its impact, one finding per root cause.
- Quality over rules: a criterion whose fix would make the design worse is raised as a point to discuss, not as a defect.

## Steps

### 1. Load the PR

```bash
gh pr view <N> -R <owner>/<repo> --json number,title,body,state,isDraft,author,headRefName,baseRefName,headRefOid,files,closingIssuesReferences,url
gh pr diff <N> -R <owner>/<repo>
python3 -I merge_gate.py check <repo> <N>
```

`check` gives what the verdict needs from the PR's metadata: sensitive paths, dependency changes, size, base, mergeability, whether evidence is needed, and the repository's `verify` commands.

Stop if the PR is closed or merged. If it is a draft, ask whether to continue.

Read the repository's review criteria: the `reviewCriteria` files of `<repo>` (relative to `<path>`), or the files its `AGENTS.md` points to. They add the project's checklist, what not to comment and the comment templates to `quality-criteria.md`. When they define a severity scale, the budget and the finding format of `quality-criteria.md` still apply. When there are none, use the templates at the end of this file.

Check for a previous AI review (its summary ends with "Revisión asistida por IA"):

```bash
gh api repos/<owner>/<repo>/pulls/<N>/reviews \
  --jq '[.[] | select(.body | contains("Revisión asistida por IA"))] | last | {id, commit_id, submitted_at}'
```

If there is one and `--full` was not passed, switch to **Follow-up mode**. Either way, the verdict of the previous review is stale once the head moved: steps 5b to 6b run again on the new head. Steps 2 and 3 still apply: the task and the spec don't change between commits.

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

Read CI with `gh pr checks <N> -R <owner>/<repo>` and note what it covers. It does not replace step 5b: CI may be off, partial, or on another commit.

### 5b. Verify the head commit

Skipped with `--no-gate`. Run every `verify` command from `check` on the head commit, in a temporary worktree outside the repository (never the user's working tree, even when it is on the PR's branch):

```bash
git -C <path> fetch origin pull/<N>/head:pr-review-<N>
git -C <path> worktree add <scratch dir>/<repo>-pr-<N> pr-review-<N>
```

- Run the commands in order from the worktree, each with its output in a log file under the scratch dir, stdin closed. An install command uses the package manager's offline cache when it can.
- A command that fails: run it once more alone (flaky tests under load are common). If it still fails, run it on the base in a second worktree (`git -C <path> worktree add <scratch dir>/<repo>-base-<N> origin/<baseRefName>`). Failing on both → pre-existing, listed, not blocking. Failing only on the head → blocking, with the failing test or error and its location.
- A command that cannot run (missing service, environment) is "no corrió" with the reason, never passed.
- Commands that touch shared resources (a shared database, remote services) are never in `verify`. If one appears, skip it and say so.

### 5c. Evidence

Skipped with `--no-gate`, or when `check` says `evidenceNeeded` is false. Otherwise run the skill named in `evidence.skill` from the worktree of step 5b, with the PR number, the head commit, the acceptance criteria in scope and the changed files. It returns one artifact per criterion with a visible or callable effect (a screenshot or a request and its response), saved under `evidence.dir`.

Look at every artifact (open each image) and mark its criterion with it: ✅ it shows the criterion working, ❌ it contradicts it, ❓ it can't show it. An ❌ here is a 🔴 finding on that criterion. When the evidence skill can't run, say why; that is a 👀 reason, never a pass.

Remove the worktrees and the `pr-review-<N>` branch at the end (Hard rules).
### 6. Consolidate

- Merge the candidates from steps 3 to 5, and merge those with the same root cause into one finding.
- Apply the repository's "what not to comment" and `quality-criteria.md` section 4: what is never a finding, and at most three 🟡, the ones with the largest payoff.
- Skip findings already raised: `gh api repos/<owner>/<repo>/pulls/<N>/comments --paginate --jq '.[] | {path, line, body}'`.
- Each finding follows `quality-criteria.md` section 5. For 🔴 and 🟠, the fix's impact includes the other repositories (step 3b): a fix that changes a contract names the screens or modules it reaches.

### 6b. Verdict

Skipped with `--no-gate`. Apply `merge-gate.md` to everything gathered: section 2 for each blocking condition (met, with its evidence, or failed, with the finding), then section 3 for the 👀 reasons. Write the verdict block for the summary:

```markdown
### <✅ Listo para merge | 👀 Revisión humana | ❌ Cambios pedidos> · <short sha>

| Condición | Estado | Evidencia |
|---|---|---|
| Hallazgos 🔴/🟠 abiertos | ✅ 0 | … |
| Criterios de aceptación | ✅ 4/4 | tests, capturas |
| Fuente funcional | ✅ alineada | IDs chequeados |
| Verificación en el head | ✅ lint, typecheck, tests, build | preexistentes: … |
| Evidencia | ✅ 3 capturas | links |
| Tests, contratos, docs, mergeable | ✅ | … |

**Para revisión humana:** <each 👀 reason: what to look at and where> (only for 👀)
**Para corregir:** <the blocking conditions, pointing to the findings> (only for ❌)
```

Also the one-line status description (140 characters at most), e.g. `Listo: 0 hallazgos, 4/4 criterios, checks y evidencia OK` or `Revisión humana: migración en src/db/migrations`.

**PR description.** When the description leaves the repository's template sections empty (what changes, how to test it, screenshots), draft them from the task, the diff and the evidence, and include the edit in what would be posted. The author's text is kept; only empty sections are filled.

### 7. Preview

In the user's language:

1. The summary block (template from the criteria).
2. A table of 🔴 and 🟠 findings: severity, `file:line`, summary, criterion. Under it, each one's complete fix and its impact.
3. The 🟡 suggestions as a short list (three at most).
4. The verdict block of step 6b.
5. What would be posted: the number of inline comments plus one summary review, the verdict label and status, the description edit and the evidence push, if any.

With `--comment`, end by asking "¿Publico esta revisión y el veredicto en <repo>#<N>?". One yes covers everything listed in point 5. With `--auto`, go straight to step 8. Without it, say it can be rerun with `--comment`.

### 8. Post (only after confirmation)

One review: 🔴 and 🟠 as inline comments (inline template, ending with `<sub>🤖 Generado por IA</sub>`), and the summary with the 🟡 suggestions as the body (ending with the "Revisión asistida por IA" footer). Write the JSON to a temp file:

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

`line` must fall inside a diff hunk of the new file. When GitHub rejects a comment with a 422, move that finding into the summary under "Hallazgos fuera del diff" and retry without it. The summary includes the verdict block.

Then, unless `--no-gate`:

1. Evidence, when `evidence.publish` is `branch`: push the artifacts as the evidence skill says, and make sure the summary links them.
2. The description edit, if any: `gh pr edit <N> -R <owner>/<repo> --body-file <file>`.
3. The verdict: `python3 -I merge_gate.py publish <repo> <N> <headRefOid> <ready|human|changes> "<status description>"`. It refuses when the head moved since the review: review the new commit instead.
4. With `approve: github` and a ✅ on a PR whose author is not the authenticated user: `gh pr review <N> -R <owner>/<repo> --approve --body "Merge gate ✅ en <short sha>: ver la revisión."`

Print the review URL and the verdict.

## Human sign-off

`--signoff "<reason>"`, only when the user asks for it on **this** PR:

1. `python3 -I merge_gate.py show <repo> <N>`. Continue only when the status on the current head is `pending` (👀). On ❌, say it needs a fix and a new review. With no status on the head (new commits), say it needs a review first.
2. Show the 👀 reasons from the last AI review and ask "¿Confirmás que revisaste <reasons> y lo marco listo para merge?".
3. After a yes: a PR comment `Revisión humana de <user>: <reason>. Merge gate ✅ en <short sha>.` ending with `<sub>🤖 Generado por IA</sub>`, then `merge_gate.py publish <repo> <N> <sha> ready "Listo con revisión humana: <reason>"`.

## Approve and merge

Only when the user explicitly asks for it on **this** PR. Approving doesn't authorize merging: confirm each one separately. GitHub rejects approving your own PR: there the merge gate's label and status are the approval.

1. Before approving or merging, read the verdict (`merge_gate.py show`). Anything other than ✅ on the current head: say which and ask whether to go ahead anyway.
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

AI comments carry `🤖 Generado por IA` or belong to a review with the AI footer; anything else in the threads was written by a person. Include the previous summary's ❌/◐ criteria. For each finding, read the code at the head commit and mark it:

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

The follow-up summary, a table of the previous findings with their new status and a one-line reason, the new 🔴/🟠 findings and the 🟡 suggestions, the new verdict block (steps 5b to 6b on the new head; previous findings still ❌ or ◐ count as open), and what would be posted (N thread replies, M new inline comments, one follow-up review). With `--comment`, ask "¿Publico el seguimiento en <repo>#<N>?" and wait for a yes. With `--auto`, go straight to F5.

### F5. Post (only after confirmation)

1. One reply per previous finding that changed status, each ending with `<sub>🤖 Generado por IA</sub>`:

   ```bash
   gh api repos/<owner>/<repo>/pulls/<N>/comments/<comment id>/replies --method POST -f body='<reply>'
   ```

   `✅ Resuelto en <sha>. <one line>` · `◐ Resuelto en parte en <sha>: falta <…>` · `❌ Sigue pendiente en <sha>.` · `💬 Tiene sentido, lo damos por cerrado.` Don't reply to an unchanged ❌ more than once across follow-ups.
2. One follow-up review (`COMMENT`, `commit_id` = current head) with the summary, the verdict block and the new 🔴/🟠 inline.
3. The verdict, as in step 8.
4. Don't resolve threads unless the user asks.

## Templates when the repository has no review criteria

Severity, budget and what is never a finding come from `quality-criteria.md`.

- Summary: one line verdict, the acceptance criteria table, the counts per severity, the 🟡 list, the checks that ran and those that didn't, then `---` and `<sub>Revisión asistida por IA</sub>`.
- Inline: `**<severity> <summary>**`, why it matters and the case that triggers it, the complete fix, its impact, then `<sub>🤖 Generado por IA</sub>`.
