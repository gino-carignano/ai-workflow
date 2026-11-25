export const meta = {
  name: 'deliver',
  description: 'Take one refined task from its issue to pull requests with a merge-gate verdict, without stopping unless an exception comes up',
  whenToUse: 'Launched by the core:deliver skill with { task, root, plugin, base }',
  phases: [
    { title: 'Brief', detail: 'task --auto: functional check, scope, contract, edge cases' },
    { title: 'Plan', detail: 'sub-issues, branches and worktrees' },
    { title: 'Spec', detail: 'OpenSpec change per repository, checked by an independent critic' },
    { title: 'Build', detail: 'tasks.md group by group, strict TDD, one commit per group' },
    { title: 'Review', detail: 'review --base --auto until clean' },
    { title: 'PR', detail: 'push and open the pull request' },
    { title: 'Gate', detail: 'pr-review --auto: verification, evidence and verdict' },
  ],
}

const { task, root, plugin, base } = args
const SKILLS = `${plugin}/skills`
const STAGES = ['none', 'plan', 'spec', 'build', 'review', 'pr', 'gate']
const MAX_CRITIC_ROUNDS = 2
const MAX_BUILD_STEPS = 40
const MAX_REVIEW_ROUNDS = 3
const MAX_GATE_FIX_ROUNDS = 2

// Every agent gets the same contract: what launching deliver authorizes, what stays forbidden,
// and that a question to the user is never an option, only a "blocked" result.
const PREAMBLE = `You are one stage of core:deliver, an autonomous delivery of the task ${task}. Project root: ${root}.

The user launched it and is not watching: never ask the user anything. If you cannot finish your stage without a decision that is not written down (the task brief, the functional source, the specs, the repository's rules), stop and return status "blocked" with the reason.

Launching deliver authorizes, only for this task and only on the issues, branches and pull requests deliver created for it: creating its sub-issues and moving them on the project board, creating its branches, committing and pushing on those branches, opening its pull requests, editing their description and posting their review and merge-gate verdict.
Still forbidden: pushing to ${base} or the default branch, merging, approving on GitHub, closing issues, the shared-database scripts (dev:, prod:), editing the functional wiki, touching branches or pull requests deliver did not create, force-pushing published commits, --no-verify, and disabling or skipping tests or hooks. If your stage needs one of these, return "blocked".

Work inside the task's worktree for each repository, never in the user's checkout. Background processes run with stdin closed. Pre-push hooks can run the whole suite for minutes: push with GIT_SSH_COMMAND='ssh -o ServerAliveInterval=30' so the remote does not drop the idle connection. Commit messages are Conventional Commits in English and end with the line "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>". After your stage, update the "Estado" section of the task brief: what is done, decisions, next step.`

const status = {
  status: { type: 'string', enum: ['done', 'blocked'] },
  reason: { type: 'string', description: 'Why it is blocked, or a one-line summary when done' },
}
const STATUS_SCHEMA = { type: 'object', properties: status, required: ['status', 'reason'] }

const BRIEF_SCHEMA = {
  type: 'object',
  properties: {
    outcome: { type: 'string', enum: ['ready', 'blocked', 'resolved'], description: 'resolved: the work is already done (task skill step 3)' },
    reason: { type: 'string' },
    briefPath: { type: 'string' },
    verdict: { type: 'string' },
    doubts: { type: 'array', items: { type: 'string' } },
    repos: {
      type: 'array',
      description: 'Repositories in scope, the one that owns the contract first',
      items: {
        type: 'object',
        properties: {
          repo: { type: 'string' },
          path: { type: 'string', description: 'Local folder of the repository' },
          needsOpenSpec: { type: 'boolean' },
          issue: { type: ['string', 'null'], description: '<repo>#<n> of the task issue for this repository, if it exists' },
          branch: { type: ['string', 'null'] },
          worktree: { type: ['string', 'null'] },
          stageDone: { type: 'string', enum: STAGES, description: 'Last delivery stage already finished, from the brief Estado, git and gh' },
          pr: { type: ['integer', 'null'] },
        },
        required: ['repo', 'path', 'needsOpenSpec', 'issue', 'branch', 'worktree', 'stageDone', 'pr'],
      },
    },
  },
  required: ['outcome', 'reason', 'briefPath', 'verdict', 'doubts', 'repos'],
}

const PLAN_SCHEMA = {
  type: 'object',
  properties: {
    ...status,
    repos: {
      type: 'array',
      items: {
        type: 'object',
        properties: { repo: { type: 'string' }, issue: { type: 'string' }, branch: { type: 'string' }, worktree: { type: 'string' } },
        required: ['repo', 'issue', 'branch', 'worktree'],
      },
    },
  },
  required: ['status', 'reason', 'repos'],
}

const CRITIC_SCHEMA = {
  type: 'object',
  properties: { approved: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } },
  required: ['approved', 'problems'],
}
const BUILD_SCHEMA = {
  type: 'object',
  properties: { ...status, remaining: { type: 'integer', description: 'Unticked tasks left in tasks.md' } },
  required: ['status', 'reason', 'remaining'],
}
const REVIEW_SCHEMA = {
  type: 'object',
  properties: { ...status, clean: { type: 'boolean', description: 'No 🔴 or 🟠 left open' }, discussed: { type: 'array', items: { type: 'string' } } },
  required: ['status', 'reason', 'clean', 'discussed'],
}
const PR_SCHEMA = {
  type: 'object',
  properties: { ...status, pr: { type: ['integer', 'null'] }, url: { type: ['string', 'null'] } },
  required: ['status', 'reason', 'pr', 'url'],
}
const GATE_SCHEMA = {
  type: 'object',
  properties: {
    ...status,
    verdict: { type: 'string', enum: ['ready', 'human', 'changes', 'none'] },
    reviewUrl: { type: ['string', 'null'] },
    toFix: { type: 'array', items: { type: 'string' }, description: 'Blocking findings and conditions, for a ❌' },
    forHuman: { type: 'array', items: { type: 'string' }, description: 'The 👀 reasons' },
  },
  required: ['status', 'reason', 'verdict', 'reviewUrl', 'toFix', 'forHuman'],
}

const after = (repo, stage) => STAGES.indexOf(repo.stageDone) >= STAGES.indexOf(stage)
const results = []
const blocked = (stage, repo, r) => ({
  outcome: 'blocked', stage, repo: repo && repo.repo, reason: (r && r.reason) || 'the agent did not return a result', results,
})

phase('Brief')
const brief = await agent(`${PREAMBLE}

Stage: brief. Follow ${SKILLS}/task/SKILL.md with --auto for ${task}. If the brief already exists, bring it up to date as that skill says.
Then, for resuming, report each repository in scope with the last delivery stage already finished: read the brief's "Estado", the task's branches and worktrees (${root}/.worktrees/<repo>-<n>), the OpenSpec change, and its pull request if any (gh pr list --head <branch>). Order the repositories with the one that owns the contract first.`, { label: 'brief', phase: 'Brief', schema: BRIEF_SCHEMA })
if (brief && brief.outcome === 'resolved') {
  return { outcome: 'resolved', stage: 'brief', reason: brief.reason, briefPath: brief.briefPath }
}
if (!brief || brief.outcome !== 'ready') {
  return { outcome: 'blocked', stage: 'brief', reason: brief ? brief.reason : 'the brief agent failed', verdict: brief && brief.verdict, doubts: brief ? brief.doubts : [], briefPath: brief && brief.briefPath }
}
log(`Brief ${brief.verdict}: ${brief.repos.map(r => r.repo).join(', ')}`)

let repos = brief.repos
if (repos.some(r => !after(r, 'plan') || !r.branch || !r.worktree)) {
  phase('Plan')
  const plan = await agent(`${PREAMBLE}

Stage: plan. Task brief: ${brief.briefPath}. Repositories in scope: ${JSON.stringify(repos.map(r => ({ repo: r.repo, issue: r.issue, branch: r.branch, worktree: r.worktree })))}.
Follow the project's AGENTS.md "Issues and branches" conventions:
- When the task is a story that needs one issue per repository and they don't exist, create the sub-issues ([Backend] / [Frontend] titles, labels, acceptance criteria as plain bullets), link them as sub-issues of the story, and add them to the project board, the ones being started in "In Progress".
- Create each missing branch with gh issue develop <n> --name <branch> --base ${base}, named per the conventions (ASCII only).
- Create a worktree per branch at ${root}/.worktrees/<repo>-<n> (git -C <repo path> fetch origin <branch> && git -C <repo path> worktree add ${root}/.worktrees/<repo>-<n> <branch>). Reuse what already exists.
Record the issues, branches and worktrees in the brief's "Estado".`, { label: 'plan', phase: 'Plan', schema: PLAN_SCHEMA })
  if (!plan || plan.status !== 'done') return blocked('plan', null, plan)
  repos = repos.map(r => {
    const p = plan.repos.find(x => x.repo === r.repo)
    return p ? { ...r, issue: p.issue, branch: p.branch, worktree: p.worktree, stageDone: after(r, 'plan') ? r.stageDone : 'plan' } : r
  })
}

for (const repo of repos) {
  const where = `Repository ${repo.repo}, worktree ${repo.worktree}, branch ${repo.branch}, task issue ${repo.issue}. Task brief: ${brief.briefPath}.`
  const result = { repo: repo.repo, pr: repo.pr, url: null, verdict: null, forHuman: [], discussed: [] }
  results.push(result)

  if (repo.needsOpenSpec && !after(repo, 'spec')) {
    phase('Spec')
    const spec = await agent(`${PREAMBLE}

Stage: spec. ${where}
Create the complete OpenSpec change for this repository (proposal, specs, design, tasks), with the workflow the project's AGENTS.md names for it, working in the worktree. The change id is the one the brief's "Cómo" gives, the same in every repository. Every acceptance criterion and every row of the brief's "Casos borde" becomes a spec scenario and a RED task in tasks.md; tasks follow the repository's RED / VERIFY RED / GREEN / VERIFY GREEN / REFACTOR structure and end with the functional docs task when the change is functional. When another repository already has its change for this task, the contract comes from it. Commit the change.`, { label: `spec:${repo.repo}`, phase: 'Spec', schema: STATUS_SCHEMA })
    if (!spec || spec.status !== 'done') return blocked('spec', repo, spec)

    for (let round = 0; ; round++) {
      const critic = await agent(`You are an independent reviewer of an OpenSpec change. You did not write it. Do not edit anything.
${where}
Read the brief and the change in the worktree (openspec/changes/<id>/). Approve it only if all of these hold:
1. Every acceptance criterion and every "Casos borde" row of the brief has a spec scenario and a RED task.
2. No scenario contradicts the brief's functional check (the functional source outranks the issue and the spec).
3. The contract (endpoints, permissions, bodies, responses, error codes) matches the brief and, across repositories, the change of the repository that owns it.
4. tasks.md follows the repository's TDD structure and its review criteria (${root}/ai-workflow.json reviewCriteria), and has the functional docs task when the change is functional.
5. Nothing in the change goes beyond the task's scope.
List each problem precisely (file, what is wrong, what it should say).`, { label: `critic:${repo.repo}#${round + 1}`, phase: 'Spec', schema: CRITIC_SCHEMA })
      if (!critic) return blocked('spec', repo, null)
      if (critic.approved) break
      if (round >= MAX_CRITIC_ROUNDS) return blocked('spec', repo, { reason: `the spec critic did not approve after ${MAX_CRITIC_ROUNDS} corrections: ${critic.problems.join(' | ')}` })
      const fix = await agent(`${PREAMBLE}

Stage: spec correction. ${where}
An independent critic rejected the OpenSpec change. Fix exactly these problems, keeping the artifacts consistent with each other, then commit:
${critic.problems.map((p, i) => `${i + 1}. ${p}`).join('\n')}`, { label: `spec-fix:${repo.repo}#${round + 1}`, phase: 'Spec', schema: STATUS_SCHEMA })
      if (!fix || fix.status !== 'done') return blocked('spec', repo, fix)
    }
  }

  if (!after(repo, 'build')) {
    phase('Build')
    for (let step = 0; ; step++) {
      if (step >= MAX_BUILD_STEPS) return blocked('build', repo, { reason: `tasks.md not finished after ${MAX_BUILD_STEPS} steps` })
      const build = await agent(`${PREAMBLE}

Stage: build. ${where}
Implement the next group of unticked tasks of the change's tasks.md (one behavior increment: its RED, GREEN and REFACTOR tasks), following the repository's apply workflow (named in the project's AGENTS.md) and strict TDD: the test is written and run and fails for the expected reason before any production code. Run the focused and related tests. Tick the tasks, commit the group.
When no task is left after your group, run every gate.verify command of this repository from ${root}/ai-workflow.json in the worktree and make them pass (a failing behavior gets its test first). A failure that also happens on ${base} is pre-existing: note it in the brief, don't fix it.
If a RED does not fail for the expected reason, or a GREEN does not pass, after 3 attempts on the same task, return "blocked".`, { label: `build:${repo.repo}#${step + 1}`, phase: 'Build', schema: BUILD_SCHEMA })
      if (!build || build.status !== 'done') return blocked('build', repo, build)
      log(`${repo.repo}: ${build.remaining} tasks left`)
      if (build.remaining === 0) break
    }
  }

  if (!after(repo, 'review')) {
    phase('Review')
    for (let round = 0; ; round++) {
      const review = await agent(`${PREAMBLE}

Stage: review, round ${round + 1}. ${where}
From the worktree, follow ${SKILLS}/review/SKILL.md with --base origin/${base} --auto: independent review of the whole branch, then the fixes it selects, each behavior fix with its regression test first. Commit the fixes. Report whether any 🔴 or 🟠 is still open, and the findings left as discussed.`, { label: `review:${repo.repo}#${round + 1}`, phase: 'Review', schema: REVIEW_SCHEMA })
      if (!review || review.status !== 'done') return blocked('review', repo, review)
      result.discussed = review.discussed
      if (review.clean) break
      if (round + 1 >= MAX_REVIEW_ROUNDS) return blocked('review', repo, { reason: `review not clean after ${MAX_REVIEW_ROUNDS} rounds: ${review.reason}` })
    }
  }

  if (!after(repo, 'pr') || !result.pr) {
    phase('PR')
    const pr = await agent(`${PREAMBLE}

Stage: pull request. ${where}
Push the branch (git push -u origin ${repo.branch}; the pre-push hooks run and must pass). If it has no open pull request yet, open one against ${base} with gh pr create --assignee @me: the description follows the repository's pull request template, carries its task line for ${repo.issue}, says what changes, why and how to test it (from the brief), and ends with "🤖 Generated with [Claude Code](https://claude.com/claude-code)". Leave the screenshots section for the merge gate's evidence. Record the PR in the brief's "Estado".`, { label: `pr:${repo.repo}`, phase: 'PR', schema: PR_SCHEMA })
    if (!pr || pr.status !== 'done' || !pr.pr) return blocked('pr', repo, pr)
    result.pr = pr.pr
    result.url = pr.url
  }

  phase('Gate')
  for (let round = 0; ; round++) {
    const gate = await agent(`${PREAMBLE}

Stage: merge gate, round ${round + 1}. ${where}
Follow ${SKILLS}/pr-review/SKILL.md for ${repo.repo}#${result.pr} with --auto: review, verification on the head, evidence, verdict, all published. Return the verdict (ready, human or changes), the review URL, the blocking findings for a ❌ and the 👀 reasons.`, { label: `gate:${repo.repo}#${round + 1}`, phase: 'Gate', schema: GATE_SCHEMA })
    if (!gate || gate.status !== 'done') return blocked('gate', repo, gate)
    result.verdict = gate.verdict
    result.forHuman = gate.forHuman
    if (gate.verdict !== 'changes') break
    if (round >= MAX_GATE_FIX_ROUNDS) return blocked('gate', repo, { reason: `merge gate still ❌ after ${MAX_GATE_FIX_ROUNDS} fix rounds: ${gate.toFix.join(' | ')}` })
    const fix = await agent(`${PREAMBLE}

Stage: fix the merge gate's findings. ${where}
The merge gate of ${repo.repo}#${result.pr} (${gate.reviewUrl}) found:
${gate.toFix.map((f, i) => `${i + 1}. ${f}`).join('\n')}
Fix each one as ${SKILLS}/review/SKILL.md step 5 says (a regression test first for behavior, the impact covered, docs updated), run the related tests and the gate.verify commands, commit and push.`, { label: `gate-fix:${repo.repo}#${round + 1}`, phase: 'Gate', schema: STATUS_SCHEMA })
    if (!fix || fix.status !== 'done') return blocked('gate', repo, fix)
  }
}

return { outcome: 'delivered', briefPath: brief.briefPath, results }
