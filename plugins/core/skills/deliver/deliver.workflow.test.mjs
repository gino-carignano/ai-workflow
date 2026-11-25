import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const source = readFileSync(new URL('./deliver.workflow.js', import.meta.url), 'utf8').replace('export const meta', 'const meta')
const ARGS = { task: 'casino-back#541', root: '/w', plugin: '/p', base: 'develop' }

// Runs the script the way the Workflow runtime does, with agent() answered by `reply(label, prompt)`.
async function run(reply) {
  const calls = []
  const agent = async (prompt, opts) => {
    calls.push(opts.label)
    return reply(opts.label, prompt)
  }
  const body = new Function('args', 'agent', 'phase', 'log', `return (async () => {${source}})()`)
  const result = await body(ARGS, agent, () => {}, () => {})
  return { result, calls }
}

const repo = (name, extra = {}) => ({
  repo: name, path: name, needsOpenSpec: true, issue: `${name}#1`, branch: `1-x`, worktree: `/w/.worktrees/${name}-1`, stageDone: 'plan', pr: null, ...extra,
})
const ready = (...repos) => ({ outcome: 'ready', reason: '', briefPath: '/w/.tasks/casino-back-541.md', verdict: 'ALINEADA', doubts: [], repos })
const done = { status: 'done', reason: 'ok' }

function happy(label, overrides = {}) {
  const key = label.split('#')[0]
  if (key in overrides) return overrides[key](label)
  if (key.startsWith('critic')) return { approved: true, problems: [] }
  if (key.startsWith('build')) return { ...done, remaining: 0 }
  if (key.startsWith('review')) return { ...done, clean: true, discussed: [] }
  if (key.startsWith('pr')) return { ...done, pr: 10, url: 'u' }
  if (key.startsWith('gate')) return { ...done, verdict: 'ready', reviewUrl: 'r', toFix: [], forHuman: [] }
  return done
}

test('stops at the brief when it is not aligned, and runs nothing else', async () => {
  const { result, calls } = await run(() => ({ outcome: 'blocked', reason: 'FALTA DEFINICIÓN de RN-045', briefPath: 'b', verdict: 'FALTA DEFINICIÓN', doubts: ['¿?'], repos: [] }))
  assert.equal(result.outcome, 'blocked')
  assert.equal(result.stage, 'brief')
  assert.deepEqual(result.doubts, ['¿?'])
  assert.deepEqual(calls, ['brief'])
})

test('ends as resolved when the work is already done, and runs nothing else', async () => {
  const { result, calls } = await run(() => ({ outcome: 'resolved', reason: 'PR #898 mergeado cita la issue', briefPath: 'b', verdict: 'YA RESUELTA', doubts: [], repos: [] }))
  assert.deepEqual([result.outcome, result.reason], ['resolved', 'PR #898 mergeado cita la issue'])
  assert.deepEqual(calls, ['brief'])
})

test('delivers back then front in series, each through every stage', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(repo('casino-back'), repo('casino-front')) : happy(label))
  assert.equal(result.outcome, 'delivered')
  assert.deepEqual(result.results.map(r => [r.repo, r.verdict]), [['casino-back', 'ready'], ['casino-front', 'ready']])
  assert.deepEqual(calls, [
    'brief',
    'spec:casino-back', 'critic:casino-back#1', 'build:casino-back#1', 'review:casino-back#1', 'pr:casino-back', 'gate:casino-back#1',
    'spec:casino-front', 'critic:casino-front#1', 'build:casino-front#1', 'review:casino-front#1', 'pr:casino-front', 'gate:casino-front#1',
  ])
})

test('plans only when a repository has no branch or worktree yet', async () => {
  const { calls } = await run(label => {
    if (label === 'brief') return ready(repo('casino-back', { branch: null, worktree: null, stageDone: 'none' }))
    if (label === 'plan') return { ...done, repos: [{ repo: 'casino-back', issue: 'casino-back#1', branch: '1-x', worktree: '/w/.worktrees/casino-back-1' }] }
    return happy(label)
  })
  assert.equal(calls[1], 'plan')
})

test('resumes after the last finished stage', async () => {
  const { calls } = await run(label => label === 'brief' ? ready(repo('casino-back', { stageDone: 'review' })) : happy(label))
  assert.deepEqual(calls, ['brief', 'pr:casino-back', 'gate:casino-back#1'])
})

test('skips OpenSpec when the repository does not need it', async () => {
  const { calls } = await run(label => label === 'brief' ? ready(repo('casino-back', { needsOpenSpec: false })) : happy(label))
  assert.ok(!calls.some(c => c.startsWith('spec') || c.startsWith('critic')))
})

test('corrects the spec when the critic rejects it, and blocks after two corrections', async () => {
  const rejected = () => ({ approved: false, problems: ['falta el escenario del rol sin permiso'] })
  const { result, calls } = await run(label => label === 'brief' ? ready(repo('casino-back')) : happy(label, { 'critic:casino-back': rejected }))
  assert.equal(result.outcome, 'blocked')
  assert.equal(result.stage, 'spec')
  assert.match(result.reason, /rol sin permiso/)
  assert.deepEqual(calls.filter(c => c.startsWith('critic') || c.startsWith('spec-fix')), [
    'critic:casino-back#1', 'spec-fix:casino-back#1', 'critic:casino-back#2', 'spec-fix:casino-back#2', 'critic:casino-back#3',
  ])
})

test('keeps building group by group until no task is left', async () => {
  let left = 3
  const { calls } = await run(label => label === 'brief' ? ready(repo('casino-back')) : happy(label, { 'build:casino-back': () => ({ ...done, remaining: --left }) }))
  assert.deepEqual(calls.filter(c => c.startsWith('build')), ['build:casino-back#1', 'build:casino-back#2', 'build:casino-back#3'])
})

test('a blocked build stops the delivery and names the repository', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(repo('casino-back'), repo('casino-front'))
    : happy(label, { 'build:casino-back': () => ({ status: 'blocked', reason: 'RED no falla', remaining: 2 }) }))
  assert.deepEqual([result.outcome, result.stage, result.repo, result.reason], ['blocked', 'build', 'casino-back', 'RED no falla'])
  assert.ok(!calls.some(c => c.includes('casino-front')))
})

test('blocks when the review is not clean after three rounds', async () => {
  const { result, calls } = await run(label => label === 'brief' ? ready(repo('casino-back'))
    : happy(label, { 'review:casino-back': () => ({ ...done, clean: false, discussed: [] }) }))
  assert.equal(result.stage, 'review')
  assert.equal(calls.filter(c => c.startsWith('review')).length, 3)
})

test('fixes a ❌ gate and reviews again until it passes', async () => {
  const verdicts = ['changes', 'ready']
  const { result, calls } = await run(label => label === 'brief' ? ready(repo('casino-back'))
    : happy(label, { 'gate:casino-back': () => ({ ...done, verdict: verdicts.shift(), reviewUrl: 'r', toFix: ['falta test'], forHuman: [] }) }))
  assert.equal(result.outcome, 'delivered')
  assert.deepEqual(calls.filter(c => c.startsWith('gate')), ['gate:casino-back#1', 'gate-fix:casino-back#1', 'gate:casino-back#2'])
})

test('a 👀 verdict ends the delivery with the reasons for the person', async () => {
  const { result } = await run(label => label === 'brief' ? ready(repo('casino-back'))
    : happy(label, { 'gate:casino-back': () => ({ ...done, verdict: 'human', reviewUrl: 'r', toFix: [], forHuman: ['migración'] }) }))
  assert.equal(result.outcome, 'delivered')
  assert.deepEqual(result.results[0].forHuman, ['migración'])
})

test('blocks when the gate is still ❌ after two fix rounds', async () => {
  const { result } = await run(label => label === 'brief' ? ready(repo('casino-back'))
    : happy(label, { 'gate:casino-back': () => ({ ...done, verdict: 'changes', reviewUrl: 'r', toFix: ['x'], forHuman: [] }) }))
  assert.equal(result.stage, 'gate')
})

test('a dead agent blocks instead of passing', async () => {
  const { result } = await run(label => label === 'brief' ? ready(repo('casino-back')) : label.startsWith('review') ? null : happy(label))
  assert.deepEqual([result.outcome, result.stage], ['blocked', 'review'])
})
