import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const source = readFileSync(new URL('./deliver.workflow.js', import.meta.url), 'utf8').replace('export const meta', 'const meta')
const ARGS = { task: 'casino-back#541', root: '/w', plugin: '/p', base: 'develop' }

// Runs the script the way the Workflow runtime does, with agent() answered by `reply(label, prompt)`.
async function run(reply, args = ARGS) {
  const calls = []
  const prompts = {}
  const options = {}
  const agent = async (prompt, opts) => {
    calls.push(opts.label)
    prompts[opts.label] = prompt
    options[opts.label] = opts
    return reply(opts.label, prompt)
  }
  const body = new Function('args', 'agent', 'phase', 'log', `return (async () => {${source}})()`)
  const result = await body(args, agent, () => {}, () => {})
  return { result, calls, prompts, options }
}

const unit = (repo, n, extra = {}) => ({
  repo, path: repo, issue: `${repo}#${n}`, base: 'develop', stackedOn: null, changeId: 'count', scope: `scope ${n}`,
  branch: `${n}-x`, worktree: `/w/.worktrees/${repo}-${n}`, stageDone: 'plan', pr: null, ...extra,
})
const ready = (...units) => ({ outcome: 'ready', reason: '', briefPath: '/w/.tasks/casino-back-541.md', verdict: 'ALINEADA', doubts: [], units })
const done = { status: 'done', reason: 'ok' }

function happy(label, overrides = {}) {
  const key = label.split('#')[0]
  for (const [prefix, answer] of Object.entries(overrides)) if (label.startsWith(prefix)) return answer(label)
  if (key.startsWith('critic')) return { approved: true, problems: [], needsDefinition: [] }
  if (key.startsWith('build')) return { ...done, remaining: 0 }
  if (key.startsWith('review')) return { ...done, clean: true, discussed: [] }
  if (key.startsWith('pr')) return { ...done, pr: 10, url: 'u' }
  if (key.startsWith('gate')) return { ...done, verdict: 'ready', reviewUrl: 'r', toFix: [], forHuman: [] }
  return done
}

test('stops at the brief when it is not aligned, and runs nothing else', async () => {
  const { result, calls } = await run(() => ({ outcome: 'blocked', reason: 'FALTA DEFINICIÓN de RN-045', briefPath: 'b', verdict: 'FALTA DEFINICIÓN', doubts: ['¿?'], units: [] }))
  assert.equal(result.outcome, 'blocked')
  assert.equal(result.stage, 'brief')
  assert.deepEqual(result.doubts, ['¿?'])
  assert.deepEqual(calls, ['brief'])
})

test('ends as resolved when the work is already done, and runs nothing else', async () => {
  const { result, calls } = await run(() => ({ outcome: 'resolved', reason: 'PR #898 mergeado cita la issue', briefPath: 'b', verdict: 'YA RESUELTA', doubts: [], units: [] }))
  assert.deepEqual([result.outcome, result.reason], ['resolved', 'PR #898 mergeado cita la issue'])
  assert.deepEqual(calls, ['brief'])
})

test('delivers back then front in series, each through every stage', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965), unit('casino-front', 228)) : happy(label))
  assert.equal(result.outcome, 'delivered')
  assert.deepEqual(result.results.map(r => [r.unit, r.verdict]), [['casino-back-965', 'ready'], ['casino-front-228', 'ready']])
  assert.deepEqual(calls, [
    'brief',
    'spec:casino-back-965', 'critic:casino-back-965#1', 'build:casino-back-965#1', 'review:casino-back-965#1', 'pr:casino-back-965', 'gate:casino-back-965#1',
    'spec:casino-front-228', 'critic:casino-front-228#1', 'build:casino-front-228#1', 'review:casino-front-228#1', 'pr:casino-front-228', 'gate:casino-front-228#1',
  ])
})

test('plans when a unit has no issue, branch or worktree yet', async () => {
  const { calls } = await run(label => {
    if (label === 'brief') return ready(unit('casino-back', 965, { issue: null, branch: null, worktree: null, stageDone: 'none' }))
    if (label === 'plan') return { ...done, units: [{ issue: 'casino-back#965', branch: '965-x', worktree: '/w/.worktrees/casino-back-965' }] }
    return happy(label)
  })
  assert.equal(calls[1], 'plan')
  assert.equal(calls[2], 'spec:casino-back-965')
})

test('blocks when the plan does not return one entry per unit', async () => {
  const { result } = await run(label => {
    if (label === 'brief') return ready(unit('casino-back', 965, { issue: null }), unit('casino-front', 228, { issue: null }))
    if (label === 'plan') return { ...done, units: [{ issue: 'casino-back#965', branch: '965-x', worktree: 'w' }] }
    return happy(label)
  })
  assert.deepEqual([result.outcome, result.stage], ['blocked', 'plan'])
})

test('resumes after the last finished stage', async () => {
  const { calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965, { stageDone: 'review' })) : happy(label))
  assert.deepEqual(calls, ['brief', 'pr:casino-back-965', 'gate:casino-back-965#1'])
})

test('skips OpenSpec when the unit has no change', async () => {
  const { calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965, { changeId: null })) : happy(label))
  assert.ok(!calls.some(c => c.startsWith('spec') || c.startsWith('critic')))
})

test('a stacked unit gets its branch on its turn, reuses the change and targets the branch below', async () => {
  const stacked = unit('casino-back', 966, { base: '965-x', stackedOn: 0, branch: null, worktree: null })
  const { result, calls, prompts } = await run(label => {
    if (label === 'brief') return ready(unit('casino-back', 965), stacked, unit('casino-front', 228))
    if (label === 'prepare:casino-back-966') return { ...done, branch: '966-x', worktree: '/w/.worktrees/casino-back-966' }
    return happy(label, { 'pr:casino-back-965': () => ({ ...done, pr: 970, url: 'u' }) })
  })
  assert.equal(result.outcome, 'delivered')
  const back966 = calls.filter(c => c.includes('966'))
  assert.deepEqual(back966, ['prepare:casino-back-966', 'build:casino-back-966#1', 'review:casino-back-966#1', 'pr:casino-back-966', 'gate:casino-back-966#1'])
  assert.ok(calls.indexOf('gate:casino-back-965#1') < calls.indexOf('prepare:casino-back-966'))
  assert.ok(calls.indexOf('gate:casino-back-966#1') < calls.indexOf('spec:casino-front-228'))
  assert.match(prompts['spec:casino-back-965'], /2 stacked pull requests/)
  assert.match(prompts['review:casino-back-966#1'], /--base origin\/965-x/)
  assert.match(prompts['pr:casino-back-966'], /against 965-x/)
  assert.match(prompts['pr:casino-back-966'], /stacked on #970/)
})

test('a stacked unit that already has its branch brings in its base before building', async () => {
  const { calls } = await run(label => {
    if (label === 'brief') return ready(unit('casino-back', 965, { stageDone: 'gate', pr: 970 }), unit('casino-back', 966, { base: '965-x', stackedOn: 0, stageDone: 'spec' }))
    if (label.startsWith('prepare')) return { ...done, branch: '966-x', worktree: 'w' }
    return happy(label)
  })
  assert.ok(calls.includes('prepare:casino-back-966'))
  assert.ok(!calls.some(c => c.startsWith('spec')))
})

test('the build counts what is left with the script, for its own issue', async () => {
  const { prompts } = await run(label => label === 'brief' ? ready(unit('casino-back', 965)) : happy(label))
  assert.match(prompts['build:casino-back-965#1'], /python3 -I \/p\/scripts\/tasks_left\.py \/w\/\.worktrees\/casino-back-965\/openspec\/changes\/count\/tasks\.md 965/)
})

test('worktrees get a database of their own, never the user one', async () => {
  const stacked = unit('casino-back', 966, { base: '965-x', stackedOn: 0, branch: null, worktree: null })
  const { prompts } = await run(label => {
    if (label === 'brief') return ready(unit('casino-back', 965, { issue: null }), stacked)
    if (label === 'plan') return { ...done, units: [{ issue: 'casino-back#965', branch: '965-x', worktree: 'w' }, { issue: 'casino-back#966', branch: null, worktree: null }] }
    if (label.startsWith('prepare')) return { ...done, branch: '966-x', worktree: 'w2' }
    return happy(label)
  })
  for (const label of ['plan', 'prepare:casino-back-966']) assert.match(prompts[label], /database of its own/, label)
  assert.match(prompts['build:casino-back-965#1'], /never the user's database/)
})

test('the implementing stages run on the configured model and the judging ones keep the session model', async () => {
  const verdicts = ['changes', 'ready']
  const stacked = unit('casino-back', 966, { base: '965-x', stackedOn: 0, branch: null, worktree: null })
  const { options } = await run(label => {
    if (label === 'brief') return ready(unit('casino-back', 965), stacked)
    if (label.startsWith('prepare')) return { ...done, branch: '966-x', worktree: 'w2' }
    if (label === 'gate:casino-back-965#1') return { ...done, verdict: verdicts.shift(), reviewUrl: 'r', toFix: ['x'], forHuman: [] }
    return happy(label)
  }, { ...ARGS, models: { implement: 'sonnet' } })
  for (const label of ['build:casino-back-965#1', 'pr:casino-back-965', 'gate-fix:casino-back-965#1', 'prepare:casino-back-966', 'build:casino-back-966#1']) {
    assert.equal(options[label].model, 'sonnet', label)
  }
  for (const label of ['brief', 'spec:casino-back-965', 'critic:casino-back-965#1', 'review:casino-back-965#1', 'gate:casino-back-965#1']) {
    assert.equal(options[label].model, undefined, label)
  }
})

test('without configured models every stage keeps the session model', async () => {
  const { options } = await run(label => label === 'brief' ? ready(unit('casino-back', 965)) : happy(label))
  assert.ok(Object.values(options).every(o => !('model' in o)))
})

test('the critic rejects a functional rule applied at a narrower scope, unit or actor, and checks how the repository already applies it', async () => {
  const { prompts } = await run(label => label === 'brief' ? ready(unit('casino-back', 965)) : happy(label))
  const critic = prompts['critic:casino-back-965#1']
  assert.match(critic, /full scope/)
  assert.match(critic, /narrower scope/)
  assert.match(critic, /different unit/)
  assert.match(critic, /already implemented elsewhere/)
})

test('manual checks are left to the merge gate evidence: the spec writes none and the build ticks them as covered', async () => {
  const { prompts } = await run(label => label === 'brief' ? ready(unit('casino-front', 228)) : happy(label))
  assert.match(prompts['spec:casino-front-228'], /no manual/)
  assert.match(prompts['build:casino-front-228#1'], /covered by the merge gate's evidence/)
})

test('a behavior no source defines stops the delivery for the user instead of being corrected', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965))
    : happy(label, { 'critic:': () => ({ approved: false, problems: ['typo'], needsDefinition: ['unidad del ajuste de PESO VIRTUAL: la wiki no la define'] }) }))
  assert.deepEqual([result.outcome, result.stage], ['blocked', 'spec'])
  assert.match(result.reason, /PESO VIRTUAL/)
  assert.ok(!calls.some(c => c.startsWith('spec-fix')))
})

test('corrects the spec when the critic rejects it, and blocks after four corrections', async () => {
  const rejected = () => ({ approved: false, problems: ['falta el escenario del rol sin permiso'] })
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965)) : happy(label, { 'critic:': rejected }))
  assert.equal(result.outcome, 'blocked')
  assert.equal(result.stage, 'spec')
  assert.match(result.reason, /rol sin permiso/)
  assert.deepEqual(calls.filter(c => c.startsWith('critic') || c.startsWith('spec-fix')), [
    'critic:casino-back-965#1', 'spec-fix:casino-back-965#1', 'critic:casino-back-965#2', 'spec-fix:casino-back-965#2',
    'critic:casino-back-965#3', 'spec-fix:casino-back-965#3', 'critic:casino-back-965#4', 'spec-fix:casino-back-965#4', 'critic:casino-back-965#5',
  ])
})

test('keeps building group by group until no task is left', async () => {
  let left = 3
  const { calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965)) : happy(label, { 'build:': () => ({ ...done, remaining: --left }) }))
  assert.deepEqual(calls.filter(c => c.startsWith('build')), ['build:casino-back-965#1', 'build:casino-back-965#2', 'build:casino-back-965#3'])
})

test('a blocked build stops the delivery and names the unit', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965), unit('casino-front', 228))
    : happy(label, { 'build:casino-back': () => ({ status: 'blocked', reason: 'RED no falla', remaining: 2 }) }))
  assert.deepEqual([result.outcome, result.stage, result.unit, result.reason], ['blocked', 'build', 'casino-back-965', 'RED no falla'])
  assert.ok(!calls.some(c => c.includes('casino-front')))
})

test('blocks when the review is not clean after three rounds', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965))
    : happy(label, { 'review:': () => ({ ...done, clean: false, discussed: [] }) }))
  assert.equal(result.stage, 'review')
  assert.equal(calls.filter(c => c.startsWith('review')).length, 3)
})

test('fixes a ❌ gate and reviews again until it passes', async () => {
  const verdicts = ['changes', 'ready']
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965))
    : happy(label, { 'gate:': () => ({ ...done, verdict: verdicts.shift(), reviewUrl: 'r', toFix: ['falta test'], forHuman: [] }) }))
  assert.equal(result.outcome, 'delivered')
  assert.deepEqual(calls.filter(c => c.startsWith('gate')), ['gate:casino-back-965#1', 'gate-fix:casino-back-965#1', 'gate:casino-back-965#2'])
})

test('a 👀 verdict ends the delivery with the reasons for the person', async () => {
  const { result } = await run(label => label === 'brief' ? ready(unit('casino-back', 965))
    : happy(label, { 'gate:': () => ({ ...done, verdict: 'human', reviewUrl: 'r', toFix: [], forHuman: ['migración'] }) }))
  assert.equal(result.outcome, 'delivered')
  assert.deepEqual(result.results[0].forHuman, ['migración'])
})

test('blocks when the gate is still ❌ after two fix rounds', async () => {
  const { result } = await run(label => label === 'brief' ? ready(unit('casino-back', 965))
    : happy(label, { 'gate:': () => ({ ...done, verdict: 'changes', reviewUrl: 'r', toFix: ['x'], forHuman: [] }) }))
  assert.deepEqual([result.outcome, result.stage], ['blocked', 'gate'])
})

test('a dead agent interrupts the delivery instead of passing or blocking it', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(unit('casino-back', 965), unit('casino-front', 228)) : label.startsWith('review') ? null : happy(label))
  assert.deepEqual([result.outcome, result.stage, result.unit], ['interrupted', 'review', 'casino-back-965'])
  assert.match(result.reason, /resume/)
  assert.ok(!calls.some(c => c.includes('casino-front')))
})

test('a dead brief agent is an interruption too', async () => {
  const { result } = await run(() => null)
  assert.deepEqual([result.outcome, result.stage], ['interrupted', 'brief'])
})
