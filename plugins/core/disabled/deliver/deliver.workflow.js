export const meta = {
  name: 'deliver',
  description: 'Take one refined task from its issue to pull requests with a merge-gate verdict, without stopping unless an exception comes up',
  whenToUse: 'Launched by the core:deliver skill with { task, root, plugin, base, models }',
  phases: [
    { title: 'Brief', detail: 'task --auto: functional check, scope, contract, edge cases' },
    { title: 'Plan', detail: 'sub-issues, branches and worktrees; stacked units when their turn comes' },
    { title: 'Spec', detail: 'OpenSpec change per repository, checked by an independent critic' },
    { title: 'Build', detail: 'tasks.md group by group, strict TDD, one commit per group' },
    { title: 'Review', detail: 'review --base --auto until clean' },
    { title: 'PR', detail: 'push and open the pull request' },
    { title: 'Gate', detail: 'pr-review --auto: verification, evidence and verdict' },
  ],
}

const { task, root, plugin, base, models = {} } = args
// Judging stages (brief, spec, critic, review, gate) keep the session model; the stages that carry out
// an approved plan can run on a cheaper one, which also spends less of the usage limit.
const implementing = models.implement ? { model: models.implement } : {}
const SKILLS = `${plugin}/skills`
const STAGES = ['none', 'plan', 'spec', 'build', 'review', 'pr', 'gate']
const MAX_CRITIC_ROUNDS = 4
const MAX_BUILD_STEPS = 40
const MAX_REVIEW_ROUNDS = 3
const MAX_GATE_FIX_ROUNDS = 2

// Every agent gets the same contract: what launching deliver authorizes, what stays forbidden,
// and that a question to the user is never an option, only a "blocked" result.
const PREAMBLE = `You are one stage of core:deliver, an autonomous delivery of the task ${task}. Project root: ${root}.

The user launched it and is not watching: never ask the user anything. If you cannot finish your stage without a decision that is not written down (the task brief, the functional source, the specs, the repository's rules), stop and return status "blocked" with the reason.

Launching deliver authorizes, only for this task and only on the issues, branches and pull requests deliver created for it: creating its sub-issues and moving them on the project board, creating its branches, committing and pushing on those branches, opening its pull requests, editing their description and posting their review and merge-gate verdict.
Still forbidden: pushing to ${base} or the default branch, merging, approving on GitHub, closing issues, the shared-database scripts (dev:, prod:), editing the functional wiki, touching branches or pull requests deliver did not create, force-pushing published commits, --no-verify, and disabling or skipping tests or hooks. If your stage needs one of these, return "blocked".

Work inside the worktree of the delivery unit you are given, never in the user's checkout, and never the user's database: in a worktree, every command that writes to a database (integration tests, migrations, seeds) uses the worktree's own database, set in its env file. Background processes run with stdin closed. Pre-push hooks can run the whole suite for minutes: push with GIT_SSH_COMMAND='ssh -o ServerAliveInterval=30' so the remote does not drop the idle connection. Commit messages are Conventional Commits in English and end with the line "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>". After your stage, update the "Estado" section of the task brief: what is done, decisions, next step.`

// Integration tests in some repositories wipe the database they run against: each worktree gets its own.
const OWN_DATABASE = `If the repository runs with a local env file that git ignores (.env), copy it from the repository's folder into the worktree and point every database it names to a database of its own for this worktree: same server, the name suffixed with the worktree's <repo>-<n> (letters, digits and underscores). Create it, apply the migrations and seed it as the repository's docs say. Reuse it when it already exists.`

const status = {
  status: { type: 'string', enum: ['done', 'blocked'] },
  reason: { type: 'string', description: 'Why it is blocked, or a one-line summary when done' },
}
const STATUS_SCHEMA = { type: 'object', properties: status, required: ['status', 'reason'] }

const UNIT = {
  type: 'object',
  properties: {
    repo: { type: 'string' },
    path: { type: 'string', description: 'Local folder of the repository' },
    issue: { type: ['string', 'null'], description: '<repo>#<n> of the issue this unit delivers, once it exists' },
    base: { type: 'string', description: `Branch its pull request targets: ${base}, or the branch of an earlier unit it is stacked on` },
    stackedOn: { type: ['integer', 'null'], description: 'Index in this list of the unit it is stacked on, or null' },
    changeId: { type: ['string', 'null'], description: 'OpenSpec change id, or null when the unit needs no change' },
    scope: { type: 'string', description: 'What this unit delivers: its acceptance criteria and its part of tasks.md' },
    branch: { type: ['string', 'null'] },
    worktree: { type: ['string', 'null'] },
    stageDone: { type: 'string', enum: STAGES, description: 'Last delivery stage already finished, from the brief Estado, git and gh' },
    pr: { type: ['integer', 'null'] },
  },
  required: ['repo', 'path', 'issue', 'base', 'stackedOn', 'changeId', 'scope', 'branch', 'worktree', 'stageDone', 'pr'],
}

const BRIEF_SCHEMA = {
  type: 'object',
  properties: {
    outcome: { type: 'string', enum: ['ready', 'blocked', 'resolved'], description: 'resolved: the work is already done (task skill step 3)' },
    reason: { type: 'string' },
    briefPath: { type: 'string' },
    verdict: { type: 'string' },
    doubts: { type: 'array', items: { type: 'string' } },
    units: {
      type: 'array',
      description: 'Delivery units, one per pull request, in delivery order: the repository that owns the contract first, a stacked unit right after the one it stacks on',
      items: UNIT,
    },
  },
  required: ['outcome', 'reason', 'briefPath', 'verdict', 'doubts', 'units'],
}

const PLAN_SCHEMA = {
  type: 'object',
  properties: {
    ...status,
    units: {
      type: 'array',
      description: 'The same units, same order, with their issue; branch and worktree only for units that are not stacked',
      items: {
        type: 'object',
        properties: { issue: { type: 'string' }, branch: { type: ['string', 'null'] }, worktree: { type: ['string', 'null'] } },
        required: ['issue', 'branch', 'worktree'],
      },
    },
  },
  required: ['status', 'reason', 'units'],
}

const PREPARE_SCHEMA = {
  type: 'object',
  properties: { ...status, branch: { type: ['string', 'null'] }, worktree: { type: ['string', 'null'] } },
  required: ['status', 'reason', 'branch', 'worktree'],
}
const CRITIC_SCHEMA = {
  type: 'object',
  properties: {
    approved: { type: 'boolean' },
    problems: { type: 'array', items: { type: 'string' } },
    needsDefinition: { type: 'array', items: { type: 'string' }, description: 'Behaviors the change decides that no source defines (functional source, brief decisions, existing code): what is undefined and where' },
  },
  required: ['approved', 'problems', 'needsDefinition'],
}
const BUILD_SCHEMA = {
  type: 'object',
  properties: { ...status, remaining: { type: 'integer', description: "Unticked tasks left in this unit's part of tasks.md" } },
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

const after = (unit, stage) => STAGES.indexOf(unit.stageDone) >= STAGES.indexOf(stage)
const keyOf = unit => (unit.issue || unit.repo).replace('#', '-')
const results = []
// A null result means the agent died (usage limit, the machine slept, an API error): that is a pause
// to resume, not a verdict on the work, and it never counts as a pass.
const stop = (stage, unit, r) => r
  ? { outcome: 'blocked', stage, unit: unit && keyOf(unit), reason: r.reason, results }
  : { outcome: 'interrupted', stage, unit: unit && keyOf(unit), reason: 'an agent stopped without a result (usage limit, the machine went to sleep, or an API error); resume the run', results }

phase('Brief')
const brief = await agent(`${PREAMBLE}

Stage: brief. Follow ${SKILLS}/task/SKILL.md with --auto for ${task}. If the brief already exists, bring it up to date as that skill says.
Then list the delivery units: one per pull request. Usually one per repository in scope. When the brief splits a repository's work into several sub-issues because one builds on another (stacked pull requests), each is a unit, its base is the branch of the unit it builds on, and the units of one repository share one OpenSpec change whose tasks.md is grouped by unit.
For resuming, give each unit the last delivery stage already finished: read the brief's "Estado", the task's branches and worktrees (${root}/.worktrees/<repo>-<n>), the OpenSpec change, and the pull request of each branch, if any (gh pr list --head <branch>).`, { label: 'brief', phase: 'Brief', schema: BRIEF_SCHEMA })
if (brief && brief.outcome === 'resolved') {
  return { outcome: 'resolved', stage: 'brief', reason: brief.reason, briefPath: brief.briefPath }
}
if (!brief) return stop('brief', null, null)
if (brief.outcome !== 'ready') {
  return { outcome: 'blocked', stage: 'brief', reason: brief.reason, verdict: brief.verdict, doubts: brief.doubts, briefPath: brief.briefPath }
}
let units = brief.units
log(`Brief ${brief.verdict}: ${units.length} units`)

if (units.some(u => !u.issue || (u.stackedOn === null && (!u.branch || !u.worktree)))) {
  phase('Plan')
  const plan = await agent(`${PREAMBLE}

Stage: plan. Task brief: ${brief.briefPath}. Delivery units: ${JSON.stringify(units.map(u => ({ repo: u.repo, issue: u.issue, base: u.base, stackedOn: u.stackedOn, scope: u.scope, branch: u.branch, worktree: u.worktree })))}.
Follow the project's AGENTS.md "Issues and branches" conventions:
- Every unit has an issue. When the task is a story and a unit's issue doesn't exist, create it as a sub-issue ([Backend] / [Frontend] title, labels, acceptance criteria as plain bullets), link it to the story, and add it to the project board: the first unit in "In Progress", the rest in "TO DO".
- For each unit that is not stacked: its branch with gh issue develop <n> --name <branch> --base ${base}, named per the conventions (ASCII only), and its worktree at ${root}/.worktrees/<repo>-<n> (git -C <repo path> fetch origin <branch> && git -C <repo path> worktree add ${root}/.worktrees/<repo>-<n> <branch>). Reuse what already exists.
- Each worktree gets a database of its own. ${OWN_DATABASE}
- Stacked units get their branch later, when their turn comes: leave branch and worktree null for them.
Record the issues, branches and worktrees in the brief's "Estado". Return the units in the same order.`, { label: 'plan', phase: 'Plan', schema: PLAN_SCHEMA })
  if (!plan || plan.status !== 'done') return stop('plan', null, plan)
  if (plan.units.length !== units.length) return stop('plan', null, { reason: `the plan returned ${plan.units.length} units for ${units.length}` })
  units = units.map((u, i) => {
    const p = plan.units[i]
    const planned = { ...u, issue: p.issue, branch: u.branch || p.branch, worktree: u.worktree || p.worktree }
    return after(u, 'plan') ? planned : { ...planned, stageDone: 'plan' }
  })
}

const specified = new Set(units.filter(u => u.changeId && after(u, 'spec')).map(u => `${u.repo}:${u.changeId}`))

for (const unit of units) {
  const key = keyOf(unit)
  const result = { unit: key, repo: unit.repo, issue: unit.issue, base: unit.base, pr: unit.pr, url: null, verdict: null, forHuman: [], discussed: [] }
  results.push(result)

  if (unit.stackedOn !== null && (!after(unit, 'build') || !unit.branch || !unit.worktree)) {
    phase('Plan')
    const below = units[unit.stackedOn]
    const prepare = await agent(`${PREAMBLE}

Stage: prepare a stacked unit. Repository ${unit.repo} (${unit.path}), issue ${unit.issue}, stacked on ${below.issue} whose branch ${unit.base} is pushed. Task brief: ${brief.briefPath}.
If the unit has no branch yet, create it with gh issue develop <n> --name <branch> --base ${unit.base} (named per the conventions, ASCII only) and its worktree at ${root}/.worktrees/<repo>-<n>. If it exists, bring in the latest commits of origin/${unit.base} with a merge (never a rebase of published commits); a conflict you cannot resolve without a decision is "blocked". The worktree gets a database of its own. ${OWN_DATABASE} Record it in the brief's "Estado".`, { label: `prepare:${key}`, phase: 'Plan', schema: PREPARE_SCHEMA, ...implementing })
    if (!prepare || prepare.status !== 'done') return stop('plan', unit, prepare)
    unit.branch = prepare.branch
    unit.worktree = prepare.worktree
  }

  const where = `Repository ${unit.repo}, worktree ${unit.worktree}, branch ${unit.branch} (base ${unit.base}), issue ${unit.issue}. This unit delivers: ${unit.scope}. Task brief: ${brief.briefPath}.`
  const change = unit.changeId && `${unit.repo}:${unit.changeId}`

  if (change && !specified.has(change)) {
    phase('Spec')
    const sharing = units.filter(u => `${u.repo}:${u.changeId}` === change).map(u => `${u.issue}: ${u.scope}`)
    const spec = await agent(`${PREAMBLE}

Stage: spec. ${where}
Create the complete OpenSpec change ${unit.changeId} for this repository (proposal, specs, design, tasks), with the workflow the project's AGENTS.md names for it, working in the worktree. The change id is the same in every repository. Every acceptance criterion and every row of the brief's "Casos borde" becomes a spec scenario and a RED task in tasks.md; tasks follow the repository's RED / VERIFY RED / GREEN / VERIFY GREEN / REFACTOR structure and end with the functional docs task when the change is functional. Write no manual verification task (a person testing the flow by hand): in this delivery the merge gate runs the app and gathers that evidence. When another repository already has its change for this task, the contract comes from it.
${sharing.length > 1 ? `This change is delivered in ${sharing.length} stacked pull requests: group tasks.md in one section per unit, in this order, each with its own functional docs task when it changes behavior:\n${sharing.map(s => `- ${s}`).join('\n')}\n` : ''}Commit the change.`, { label: `spec:${key}`, phase: 'Spec', schema: STATUS_SCHEMA })
    if (!spec || spec.status !== 'done') return stop('spec', unit, spec)

    for (let round = 0; ; round++) {
      const critic = await agent(`You are an independent reviewer of an OpenSpec change. You did not write it. Do not edit anything.
${where}
Read the brief and the change ${unit.changeId} in the worktree (openspec/changes/${unit.changeId}/). Approve it only if all of these hold:
1. Every acceptance criterion and every "Casos borde" row of the brief has a spec scenario and a RED task.
2. No scenario contradicts the brief's functional check (the functional source outranks the issue and the spec). Read every rule the brief cites (RN, VAL, PD, F, CA…) in the functional source itself, with the project's functional check skill, and check the spec applies each one at its full scope: a narrower scope (some operations where the rule says all), a different unit (by denomination where it says by amount) or a different actor is a contradiction, not a risk to note. When the rule is already implemented elsewhere in the repository, the spec follows that implementation or says why not.
3. The contract (endpoints, permissions, bodies, responses, error codes) matches the brief and, across repositories, the change of the repository that owns it.
4. tasks.md follows the repository's TDD structure and its review criteria (${root}/ai-workflow.json reviewCriteria), has the functional docs task when the change is functional${sharing.length > 1 ? ', and is grouped in one section per stacked unit, each section deliverable on its own' : ''}.
5. Nothing in the change goes beyond the task's scope.
6. Every behavior the change decides has a source: the functional source, a decision recorded in the brief, or how the repository already does it. A behavior none of them defines (often written as an "unsourced decision" or an assumption) goes in needsDefinition, not in problems: the person who owns the task decides it, never the agents.
List each problem precisely (file, what is wrong, what it should say).`, { label: `critic:${key}#${round + 1}`, phase: 'Spec', schema: CRITIC_SCHEMA })
      if (!critic) return stop('spec', unit, null)
      if (critic.needsDefinition && critic.needsDefinition.length) {
        return stop('spec', unit, { reason: `needs a definition before going on: ${critic.needsDefinition.join(' | ')}` })
      }
      if (critic.approved) break
      if (round >= MAX_CRITIC_ROUNDS) return stop('spec', unit, { reason: `the spec critic did not approve after ${MAX_CRITIC_ROUNDS} corrections: ${critic.problems.join(' | ')}` })
      const fix = await agent(`${PREAMBLE}

Stage: spec correction. ${where}
An independent critic rejected the OpenSpec change ${unit.changeId}. Fix exactly these problems, keeping the artifacts consistent with each other, then commit:
${critic.problems.map((p, i) => `${i + 1}. ${p}`).join('\n')}`, { label: `spec-fix:${key}#${round + 1}`, phase: 'Spec', schema: STATUS_SCHEMA })
      if (!fix || fix.status !== 'done') return stop('spec', unit, fix)
    }
    specified.add(change)
  }

  if (!after(unit, 'build')) {
    phase('Build')
    for (let step = 0; ; step++) {
      if (step >= MAX_BUILD_STEPS) return stop('build', unit, { reason: `tasks not finished after ${MAX_BUILD_STEPS} steps` })
      const build = await agent(`${PREAMBLE}

Stage: build. ${where}
Implement the next group of unticked tasks${unit.changeId ? ` of this unit's part of openspec/changes/${unit.changeId}/tasks.md` : ''} (one behavior increment: its RED, GREEN and REFACTOR tasks), following the repository's apply workflow (named in the project's AGENTS.md) and strict TDD: the test is written and run and fails for the expected reason before any production code. ${unit.changeId ? '' : 'Without a change, the plan is the brief: a fix starts with the test that reproduces the bug. '}Run the focused and related tests. Tick the tasks, commit the group. Never touch the tasks of other units. A task that asks for a manual check by a person is ticked with the note "covered by the merge gate's evidence", never left open or reported as blocked.
${unit.changeId ? `"remaining" is exactly what this prints after you tick, never your own count: python3 -I ${plugin}/scripts/tasks_left.py ${unit.worktree}/openspec/changes/${unit.changeId}/tasks.md ${unit.issue.split('#')[1]}` : '"remaining" is the number of acceptance criteria of this unit still without a passing test.'}
When no task of this unit is left after your group, run every gate.verify command of this repository from ${root}/ai-workflow.json in the worktree and make them pass (a failing behavior gets its test first). A failure that also happens on ${unit.base} is pre-existing: note it in the brief, don't fix it.
If a RED does not fail for the expected reason, or a GREEN does not pass, after 3 attempts on the same task, return "blocked".`, { label: `build:${key}#${step + 1}`, phase: 'Build', schema: BUILD_SCHEMA, ...implementing })
      if (!build || build.status !== 'done') return stop('build', unit, build)
      log(`${key}: ${build.remaining} tasks left`)
      if (build.remaining === 0) break
    }
  }

  if (!after(unit, 'review')) {
    phase('Review')
    for (let round = 0; ; round++) {
      const review = await agent(`${PREAMBLE}

Stage: review, round ${round + 1}. ${where}
From the worktree, follow ${SKILLS}/review/SKILL.md with --base origin/${unit.base} --auto: independent review of this unit's branch, then the fixes it selects, each behavior fix with its regression test first. Commit the fixes. Report whether any 🔴 or 🟠 is still open, and the findings left as discussed.`, { label: `review:${key}#${round + 1}`, phase: 'Review', schema: REVIEW_SCHEMA })
      if (!review || review.status !== 'done') return stop('review', unit, review)
      result.discussed = review.discussed
      if (review.clean) break
      if (round + 1 >= MAX_REVIEW_ROUNDS) return stop('review', unit, { reason: `review not clean after ${MAX_REVIEW_ROUNDS} rounds: ${review.reason}` })
    }
  }

  if (!after(unit, 'pr') || !result.pr) {
    phase('PR')
    const below = unit.stackedOn !== null ? results[unit.stackedOn] : null
    const pr = await agent(`${PREAMBLE}

Stage: pull request. ${where}
Push the branch (git push -u origin ${unit.branch}; the pre-push hooks run and must pass). If it has no open pull request yet, open one against ${unit.base} with gh pr create --assignee @me: the description follows the repository's pull request template, carries its task line for ${unit.issue}, says what changes, why and how to test it (from the brief), ${below ? `says it is stacked on #${below.pr} and must be merged after it, ` : ''}and ends with "🤖 Generated with [Claude Code](https://claude.com/claude-code)". Leave the screenshots section for the merge gate's evidence. Record the PR in the brief's "Estado".`, { label: `pr:${key}`, phase: 'PR', schema: PR_SCHEMA, ...implementing })
    if (!pr || pr.status !== 'done' || !pr.pr) return stop('pr', unit, pr)
    result.pr = pr.pr
    result.url = pr.url
  }

  phase('Gate')
  for (let round = 0; ; round++) {
    const gate = await agent(`${PREAMBLE}

Stage: merge gate, round ${round + 1}. ${where}
Follow ${SKILLS}/pr-review/SKILL.md for ${unit.repo}#${result.pr} with --auto: review, verification on the head, evidence, verdict, all published. Return the verdict (ready, human or changes), the review URL, the blocking findings for a ❌ and the 👀 reasons.`, { label: `gate:${key}#${round + 1}`, phase: 'Gate', schema: GATE_SCHEMA })
    if (!gate || gate.status !== 'done') return stop('gate', unit, gate)
    result.verdict = gate.verdict
    result.forHuman = gate.forHuman
    if (gate.verdict !== 'changes') break
    if (round >= MAX_GATE_FIX_ROUNDS) return stop('gate', unit, { reason: `merge gate still ❌ after ${MAX_GATE_FIX_ROUNDS} fix rounds: ${gate.toFix.join(' | ')}` })
    const fix = await agent(`${PREAMBLE}

Stage: fix the merge gate's findings. ${where}
The merge gate of ${unit.repo}#${result.pr} (${gate.reviewUrl}) found:
${gate.toFix.map((f, i) => `${i + 1}. ${f}`).join('\n')}
Fix each one as ${SKILLS}/review/SKILL.md step 5 says (a regression test first for behavior, the impact covered, docs updated), run the related tests and the gate.verify commands, commit and push.`, { label: `gate-fix:${key}#${round + 1}`, phase: 'Gate', schema: STATUS_SCHEMA, ...implementing })
    if (!fix || fix.status !== 'done') return stop('gate', unit, fix)
  }
}

return { outcome: 'delivered', briefPath: brief.briefPath, results }
