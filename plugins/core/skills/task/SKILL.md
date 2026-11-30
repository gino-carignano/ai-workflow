---
name: task
description: Build the context brief for a task before any code is written. Reads the GitHub issue, decides which of the project's repositories it touches, pulls only the matching docs, specs and code, runs the project's functional check when it has one, and writes a one-page brief for the user to approve. The brief also keeps the task's state, so another agent can resume it. Use when the user starts a task, fix or feature by issue (`/task backend#719`, `/task 123`, an issue URL) or by description, or asks to resume one.
argument-hint: <repo>#<n> | <issue URL> | <n> | <description> [--auto]
---

# Task brief

Start every task from a short brief the user has checked, not from open exploration. The context is gathered once, here, so later steps (OpenSpec, apply, fix) read the brief instead of rediscovering it.

This skill does not write code, create OpenSpec changes or create branches.

`--auto` is for the `deliver` orchestrator: the brief is written the same way, nothing is asked, and step 6 returns the outcome instead of waiting. Anything that would be a question to the user goes to "Dudas y riesgos", which stops the delivery.

## 0. Load the project configuration

```bash
python3 -I <this skill's folder>/../../scripts/aiw_config.py
```

It returns the project's `root`, its GitHub `owner` and `repos` (each with its local `path` and `reviewCriteria`), the `branchIssue` patterns, the `briefs` folder and the optional `functionalCheck` and `github.storyRepo`. Every path below is relative to `root`. Also read the project's `AGENTS.md` (and each repository's, for the repositories in scope): it says where the docs live and the project's conventions for issues, branches and OpenSpec.

Read `<this skill's folder>/../../references/quality-criteria.md`: the brief plans the work against the same criteria the reviews will apply.

## 1. Resolve the task

| Input | Issue |
|---|---|
| `<repo>#<n>` or an issue URL | that one |
| bare `<n>` | look it up in every repository of the config. One match → that one. Several → show their titles and ask which. Say which repo you resolved in the brief |
| free text | no issue: use the text as the task |

Brief path: `<root>/<briefs>/<repo>-<n>.md`, or `<root>/<briefs>/<slug>.md` without an issue.

If the brief already exists, read it and compare the issue's `updatedAt` with the one it records. Same → show it and go to step 6. Different → re-read the issue and update only the sections that change.

```bash
gh issue view <n> -R <owner>/<repo>
gh issue view <n> -R <owner>/<repo> --json updatedAt,url,labels
# only when the header shows comments > 0:
gh issue view <n> -R <owner>/<repo> --json comments --jq '.comments[] | "\(.author.login): \(.body)"'
```

Read the parent issue (user story) only when the task points to it for decisions or acceptance criteria, and nothing above it. List other referenced issues and PRs; open one only if the criteria depend on it.

## 2. Scope

Which repositories the task touches, from its labels, its repository and title, and what it asks. With a single repository there is nothing to decide. A task touches more than one when one repository needs something the other does not have or has differently (an endpoint, a field, a permission, an error). If it is unclear, decide after step 4.

## 3. Current state

For each repository in scope:

- Branches for the task: `git -C <path> branch -a --list '*<n>-*'`.
- OpenSpec: `cd <path> && openspec list --json`. Look for a change named in the issue or matching its slug.

**Already done?** An open issue is not proof that the work is pending: pull requests often don't close their issue. Look in every repository of the config, against the up-to-date base branch (`git -C <path> fetch origin <base>`):

```bash
gh pr list -R <owner>/<repo> --state merged --search "<n>" --json number,title,mergedAt,body
git -C <path> log origin/<base> --oneline -E --grep='#<n>([^0-9]|$)'
git -C <path> grep -n -E '#<n>([^0-9]|$)' origin/<base> -- <the repository's test folders>
```

Keep only real references to this issue (`#<n>` of this repository, or its URL; not another repository's number). Then read the code the hits point to and compare it with each acceptance criterion:

- Every criterion met → verdict **YA RESUELTA**: record the pull requests, commits and tests that prove it, and stop at step 6. The only thing left is closing the issue, which the user decides.
- Some met → record what is done; the brief plans only the rest.
- None → continue.

## 4. Context, with a budget

Follow the project's guidance on where things live (its `AGENTS.md`). Budget:

- Open only the files of the task's module. List folders, do not read them.
- One Codegraph query per repository, naming the symbols or files you expect. A second only if the first missed. No grep-and-read loops, no subagents.
- Never read a whole spec, schema or docs folder: grep the heading and read that section.
- For an API, record each endpoint's permission, body, response and error codes, with `file:line`.

**Contract check** (the task spans repositories, or calls an API another repository owns): compare what the caller uses or needs with the owner's code. For each mismatch, give the endpoint, `file:line` and what differs. The owner's code is the contract.

### 4b. Functional check

Only when the configuration names a `functionalCheck` skill: run that skill's check procedure on the issue and record its verdict and differences. It outranks the issue on what the system must do, and it does not count against the budget above. Also list current code or specs that contradict it.

Read every rule the task touches in the functional source itself, not only the issue's wording, and plan each one at its full scope: a plan that applies a rule more narrowly (some operations where it says all), with a different unit (by denomination where it says by amount) or with a different actor is DIFIERE, never a risk to note. When the rule is already implemented somewhere else in the code (Codegraph or grep for its ID and for the concepts it names), record where and plan the task the same way.

### 4c. Edge cases and applicable criteria

- Build the edge-case matrix of `quality-criteria.md` section 3 for each operation the task adds or alters, from the states, roles and data you found in step 4. Each row gets its expected behavior and its source (functional check, spec, task); a row nobody defines goes to "Dudas y riesgos".
- From the `reviewCriteria` of each repository in scope, list only the lines this task can break (for example "every query filters by sala", "a mutation invalidates the queries it makes stale"). Read the headings and grep; do not paste the documents.
- Existing helpers, constants, labels or hooks the task should reuse, found with the step 4 query, go in "Dónde cambiar".

### 4d. Complexity and model

For each repository in scope, classify the files planned in "Dónde cambiar":

```bash
python3 -I <this skill's folder>/../../scripts/complexity.py <repo> --paths <planned file>...
```

The task is `deep` when any repository comes back `deep`, or when the plan itself adds what the project's `complexity.deepPatterns` describe (a transaction, a lock, raw SQL) even in a file that is not sensitive. Otherwise it is `standard`. Record the level, the reasons and `models.claude`; without a configured model, leave the model out.

## 5. Write the brief

In the user's language, with identifiers, paths and messages verbatim. Paths relative to `root`, with lines. About 100 lines at most. Drop a section that does not apply.

```markdown
# <repo>#<n> · <title>
Issue: <url> · actualizado: <updatedAt> · alcance: <repos> · padre: <repo>#<n>
Complejidad: standard | deep · modelo para implementar: <models.claude> · motivos: <reasons, o "ninguno">

## Objetivo
1 a 3 líneas.

## Criterios de aceptación
- literales del issue (los deducidos, marcados "(deducido)")

## Verificación funcional · ALINEADA | DIFIERE | FALTA DEFINICIÓN
(solo con functionalCheck: veredicto, diferencias, código o spec que la contradice, mensaje para el responsable si no está ALINEADA)

## Estado actual
- Ramas · changes de OpenSpec · issues/PRs relacionados
- Qué existe ya y sobre qué se apoya la tarea

## Contrato
| Endpoint | Permiso | Body / query | Respuesta | Errores | Estado |
Fuente: `file:line`. Diferencias: …

## Casos borde
| Operación | Caso (estado · rol · dato · concurrencia · UI) | Comportamiento esperado | Fuente | Test |
Solo las combinaciones que pueden pasar. "No aplica" lleva el porqué.

## Criterios de review que aplican
- <repo>: las reglas de sus criterios que esta tarea puede romper, una por línea

## Dónde cambiar
### <repo>
- `path:line`: qué y por qué
- Reutilizar: helpers, constantes, labels o hooks existentes

## Cómo
- OpenSpec: hace falta o no y por qué, según la guía de cada repo. Id del change: `<slug>`, el mismo en cada repo. Cada fila de "Casos borde" pasa a un escenario de la spec y a una tarea RED de `tasks.md`.
- Rama: según la convención del proyecto.
- Tests (TDD): los que se escriben primero y deben fallar, con archivo y comportamiento, incluidas las filas de "Casos borde".
- Docs funcionales: dónde van, si es funcionalidad nueva o cambio de comportamiento.
- Antes del PR: `review --base <rama base>`, que revisa la rama completa con los mismos criterios que el PR review.

## Dudas y riesgos
- Cada una es una pregunta para el usuario, o "ninguna".

## Estado
- Hecho: nada todavía.
- Decisiones: —
- Próximo paso: aprobar este brief.
```

## 6. Stop

With `--auto`, don't wait. Return the brief's path, the scope, the functional verdict and the open questions, and one outcome: **resolved** when step 3 found the task already done; **ready** when the verdict is ALINEADA (or there is no functional check) and "Dudas y riesgos" says "ninguna"; **blocked** otherwise, with the drafted message for whoever settles it. Record the outcome in "Estado".

Without `--auto`: show the brief's path, the scope, the functional verdict (if any), the complexity with the model to implement with, and the open questions, then stop and wait. When that model differs from the session's, say so in one line: the user switches with `/model <model>` before implementing, since a session cannot change its own model.

If step 3 found the task already done, show the evidence and suggest closing the issue (with a comment pointing to it), without doing it. If the functional verdict is not ALINEADA, the next step is to settle the task or the functional source, not a change: show the drafted message and do not suggest a proposal. Once the user says how it was resolved, record it in the brief.

Otherwise, suggest the next step without running it: an OpenSpec change in each repository in scope, using that repository's OpenSpec workflow (the project's `AGENTS.md` says how to invoke it), whose specs and `tasks.md` carry the rows of "Casos borde". When the task spans repositories, the change in the repository that owns the contract goes first. A bug where the code contradicts an existing spec is fixed directly, test first.

## Keeping the brief current

The brief is where the task's state lives, not the conversation. When a decision changes the scope, contract or plan, update its sections. After each step of the work, update **Estado**: what is done, the decisions taken and the next step. A session can end without warning, and the next agent starts from this file.
