# Quality criteria

One set of criteria for building a change and for reviewing it. The developer works to them (the task brief, the spec, the tests, the check before finishing) and every review in this plugin applies them (`review` on the local diff, `pr-review` on a pull request). A review should confirm the work, not discover it.

## 1. Sources

1. The repository's review criteria: the `reviewCriteria` files of that repository in `ai-workflow.json` (relative to its `path`), or the files its `AGENTS.md` points to. They hold the project's own checklist and examples.
2. This file, for everything the project's criteria do not cover.

On a project rule, the project's criteria win. Sections 4 to 6 of this file (severity and budget, finding format, follow-up rounds) always apply.

## 2. What a change must get right

Most important first. While developing, each point is a question to answer before calling the work done; in a review, each is something to check.

1. **Correctness:** logic, conditions, empty or `null` values, errors that are swallowed or reported with the wrong message or field.
2. **Edge cases:** every case in the matrix of section 3, handled and tested.
3. **Security and permissions:** authorization on every new entry point, tenant or scope isolation on every query, validated untrusted input, no secrets.
4. **Contracts:** routes, request and response shapes, error codes, events and shared types that other modules or repositories use. A change to one is intentional, in the spec, and announced to whoever consumes it.
5. **Data consistency:** writes that must be atomic stay in one transaction; caches, queries and derived state that a write makes stale are refreshed.
6. **Tests:** every behavior change has a test written first; every fix has a regression test; assertions fail when the implementation is broken; no new `.only` / `.skip`.
7. **Design and reuse:** before adding a helper, constant, label, hook or service, look for an existing one (Codegraph first) and reuse or extend it. No duplicated logic, responsibilities in the right layer, small units.
8. **Docs:** a functional change ships its functional documentation; specs, endpoint docs and notes for other teams describe the code as it is.

## 3. Edge-case matrix

For every operation the change adds or alters, list what it can meet:

| Axis | Examples |
|---|---|
| State of each entity it reads or writes | open, closed, cancelled, pending, in progress, already processed |
| Who can reach it | each role with the permission, a role holding several permissions at once, a user from another scope |
| Shape of the data | decimals, zero, negatives, empty lists, duplicates, missing or deleted relations, very long values |
| Concurrency and order | the same operation twice, a related operation in progress (a count, a closing), a retry after an error |
| What the user sees | loading, error, empty, stale data after a write, a dialog closed mid-request |

Only the combinations that can happen. Each one ends as a decision: the expected behavior (from the functional source, the spec or the task; when none defines it, it is a question for the user) and a test that fails first, or "does not apply, because …".

While developing, the matrix goes in the task brief, each row becomes a scenario of the spec and a RED task in the OpenSpec change's `tasks.md`, so test-driven development covers it. A review checks the same matrix against the diff.

## 4. Severity and budget

| Level | Meaning |
|---|---|
| 🔴 | Breaks behavior, security or data in a reachable case, or misses an acceptance criterion in scope |
| 🟠 | A real problem that will cause trouble soon: changed behavior without a test, a contract change without a note, a clear violation of a project rule, a design problem that makes the next change harder |
| 🟡 | An improvement with a concrete payoff: removes a duplication the change created, prevents a likely mistake, makes an error diagnosable |

At most three 🟡 per review, the ones with the largest payoff; the rest are dropped, not listed. These are never findings:

- style a linter or formatter covers, personal preferences, equivalent alternatives;
- lines the change did not touch, including duplication that predates it (a serious problem there is mentioned once in the summary);
- non-goals and work that belongs to another task;
- a "could also" the task does not need.

A finding that cannot be pointed to in the diff and confirmed by reading the code is dropped or, if it is still likely, downgraded to 🟡.

## 5. Finding format

Each finding, numbered:

- severity, `file:line` (in the new version), a one-line summary;
- what happens, in plain words, for a reader who doesn't know the code: what a user or the business sees, in which situation, with one concrete example;
- the problem and the case that triggers it (state, role, input);
- **the complete fix**, not the smallest patch that silences it;
- **its impact**, for 🔴 and 🟠: what else goes through the code the fix changes (callers, roles, states, screens or repositories that use the contract), how each behaves after the fix, the tests the fix adds, and the specs or docs it updates. If nothing else is affected, say so;
- the criterion it comes from.

Findings with the same root cause are one finding listing every location. A complete fix that exceeds the task (a migration, another module, another team's code) is proposed as a separate issue, not as a partial patch. A finding whose fix would make the design worse is a point to discuss, with that reasoning.

Applying a fix follows the same rules as any change: a regression test first when it changes behavior, the impact above covered with tests, the docs updated, and the fix's own diff checked against this file before calling it done.

## 6. Rounds

The first review of a change reports everything that qualifies, in one pass. A later round (a second local review, a pull request follow-up) closes the change; it does not reopen it:

- Each previous finding gets a status: fixed, partly fixed (what is missing), pending, or answered (a convincing reason closes it for good).
- New findings only on lines the new commits added or changed, and only 🔴 or 🟠. A new 🟡 only when the fix itself introduced it.
- A problem on lines an earlier round already reviewed is not raised as a finding. If it is 🔴, it is mentioned once in the summary as missed by that round, so these criteria can be improved.
- A fix that breaks something its impact should have covered is that finding, partly fixed, not a new one.
