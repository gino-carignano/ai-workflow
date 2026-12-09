# Merge gate

What a pull request must prove before the review marks it ready to merge. `pr-review` computes the verdict and publishes it; a person merges. The gate replaces the GitHub approval, which an author cannot give to their own pull request, with a verdict anyone can read in the list of pull requests and that branch protection can require.

## 1. The three verdicts

| Verdict | Label | Commit status (`gate.statusContext`) | Meaning |
|---|---|---|---|
| ✅ Listo para merge | `gate.labels.ready` | `success` | Every condition in section 2 holds and nothing in section 3 applies. Whoever merges reads the verdict comment, not the code |
| 👀 Revisión humana | `gate.labels.human` | `pending` | Nothing blocks, but something listed in section 3 needs a person. The comment names each reason and what to look at |
| ❌ Cambios pedidos | `gate.labels.changes` | `failure` | At least one blocking condition of section 2 fails |

The status is set on the head commit, so a new push leaves the pull request without a verdict until the next review: a stale ✅ cannot survive a change. The label is only for visibility and every run replaces it.

## 2. Blocking conditions (all required for ✅)

Each condition records its evidence in the verdict comment.

1. **Findings.** No open 🔴 or 🟠: new ones, and earlier ones that are still ❌ pending or ◐ partly fixed. 🟡 never block.
2. **Acceptance criteria.** Every criterion in scope is ✅, with the evidence that proves it: a test, the verification run, or the evidence of step 5. ❌ blocks. A ❓ the evidence could not settle goes to section 3.
3. **Functional source.** The project's functional check (`functionalCheck`) finds the change aligned. A change that contradicts the functional source blocks, and applying one of its rules at a narrower scope, with a different unit or with a different actor than the source says is a contradiction. Only a real gap or ambiguity in the source (it says nothing, or two of its rules disagree once read in full) goes to section 3.
4. **Verification on the head commit.** Every `gate.verify` command of the repository passes in a clean worktree of the head commit. A command that also fails on the base branch is pre-existing: it is listed and does not block. A command that fails only on the head blocks.
5. **Evidence.** When the repository has an `evidence` skill and the change matches `evidence.when`, the evidence was taken from the head commit and it shows each criterion in scope working (section 4).
6. **Tests.** Behavior changes come with tests, fixes with a regression test, no new `.only` / `.skip`, and no test removed or weakened without a reason the pull request states. A violation is already a 🟠 under `quality-criteria.md`.
7. **Contracts.** No contract change that the project's other repositories use goes unannounced (step 3b of `pr-review`).
8. **Docs.** A functional change ships its functional documentation.
9. **Mergeable.** No conflicts with the base, and the base is one of `gate.baseBranches` when the config lists them, or the branch of another open pull request (a stacked pull request, merged after the one below it).

## 3. Reasons for a human (👀)

Any of these turns a ✅ into 👀. They never turn a ❌ into 👀.

- The pull request touches a path of the repository's `gate.sensitive` list. The comment names the rule's reason (migration, permissions, money flow) and the files, so the person knows what to look at.
- Dependencies changed (manifest or lockfile), unless the pull request only bumps versions that the repository's dependency bot opened.
- More than `gate.maxLines` lines of production code changed (tests, docs, specs, lockfiles and generated files don't count, nor the paths in `gate.notCounted`): past that size a single review misses too much.
- No task or no acceptance criteria were found, so nothing defines "done".
- A criterion in scope stayed ❓.
- The functional check found a gap or an ambiguity in the functional source (a question for whoever owns it).
- A 🔴 or 🟠 was closed because the author answered it, not because it was fixed (💬): a person confirms the answer.
- A verification command or the evidence could not run (environment, missing data). The comment says which and why. It never counts as passed.

## 4. Evidence

Reading the code proves what the code says, not what the user sees. When the repository names an evidence skill, the review runs it against the head commit and gets, for each criterion in scope that has a visible or callable effect, an artifact: a screenshot of the screen, or the request and response of the endpoint. The reviewer looks at each artifact, compares it with the criterion, and marks the criterion with it. An artifact that contradicts a criterion is a ❌ on that criterion.

Artifacts are kept under the project's `evidence.dir`. When `evidence.publish` is `branch`, they are also pushed to the orphan branch `evidence.branch` of the repository and linked from the verdict comment, so the pull request shows them without anyone uploading images by hand.

## 5. Human sign-off

A 👀 becomes ✅ only when a person asks for it on that pull request (`pr-review <pr> --signoff "<reason>"`), after the skill shows the 👀 reasons again. It works only on the same head commit the verdict was given for, records who signed off and why in a comment, and sets the status to `success`. A ❌ never gets a sign-off: it needs a fix and a new review.

## 6. GitHub approval

`gate.approve` decides what a ✅ does besides the label and the status:

- `label` (default): nothing else.
- `github`: also an `APPROVE` review, when the pull request's author is not the authenticated user. GitHub rejects self-approval, so the pull requests of the user stay with the label and the status.

Merging is always a person's call.

## 7. Enforcing it

The gate is advisory until the repository requires it. To make the verdict binding, the repository's branch protection or ruleset for the base branches requires the status check `gate.statusContext`. That is a repository setting for whoever administers it, not something the review changes.
