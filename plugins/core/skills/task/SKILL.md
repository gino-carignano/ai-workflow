---
name: task
description: Build the context brief for a task before any code is written. Reads the GitHub issue, decides which of the project's repositories it touches, pulls only the matching docs, specs and code, runs the project's functional check when it has one, and writes a one-page brief for the user to approve. The brief also keeps the task's state, so another agent can resume it. Use when the user starts a task, fix or feature by issue (`/task backend#719`, `/task 123`, an issue URL) or by description, or asks to resume one.
argument-hint: <repo>#<n> | <issue URL> | <n> | <description>
---

# Task brief

Start every task from a short brief the user has checked, not from open exploration. The context is gathered once, here, so later steps (OpenSpec, apply, fix) read the brief instead of rediscovering it.

This skill does not write code, create OpenSpec changes or create branches.

## 0. Load the project configuration

```bash
python3 -I <this skill's folder>/../../scripts/aiw_config.py
```

It returns the project's `root`, its GitHub `owner` and `repos` (each with its local `path`), the `branchIssue` patterns, the `briefs` folder and the optional `functionalCheck` and `github.storyRepo`. Every path below is relative to `root`. Also read the project's `AGENTS.md` (and each repository's, for the repositories in scope): it says where the docs live and the project's conventions for issues, branches and OpenSpec.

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

## 4. Context, with a budget

Follow the project's guidance on where things live (its `AGENTS.md`). Budget:

- Open only the files of the task's module. List folders, do not read them.
- One Codegraph query per repository, naming the symbols or files you expect. A second only if the first missed. No grep-and-read loops, no subagents.
- Never read a whole spec, schema or docs folder: grep the heading and read that section.
- For an API, record each endpoint's permission, body, response and error codes, with `file:line`.

**Contract check** (the task spans repositories, or calls an API another repository owns): compare what the caller uses or needs with the owner's code. For each mismatch, give the endpoint, `file:line` and what differs. The owner's code is the contract.

### 4b. Functional check

Only when the configuration names a `functionalCheck` skill: run that skill's check procedure on the issue and record its verdict and differences. It outranks the issue on what the system must do, and it does not count against the budget above. Also list current code or specs that contradict it.

## 5. Write the brief

In the user's language, with identifiers, paths and messages verbatim. Paths relative to `root`, with lines. About 80 lines at most. Drop a section that does not apply.

```markdown
# <repo>#<n> · <title>
Issue: <url> · actualizado: <updatedAt> · alcance: <repos> · padre: <repo>#<n>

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

## Dónde cambiar
### <repo>
- `path:line`: qué y por qué

## Cómo
- OpenSpec: hace falta o no y por qué, según la guía de cada repo. Id del change: `<slug>`, el mismo en cada repo.
- Rama: según la convención del proyecto.
- Tests (TDD): los que se escriben primero y deben fallar, con archivo y comportamiento.
- Docs funcionales: dónde van, si es funcionalidad nueva o cambio de comportamiento.

## Dudas y riesgos
- Cada una es una pregunta para el usuario, o "ninguna".

## Estado
- Hecho: nada todavía.
- Decisiones: —
- Próximo paso: aprobar este brief.
```

## 6. Stop

Show the brief's path, the scope, the functional verdict (if any) and the open questions, then stop and wait.

If the functional verdict is not ALINEADA, the next step is to settle the task or the functional source, not a change: show the drafted message and do not suggest a proposal. Once the user says how it was resolved, record it in the brief.

Otherwise, suggest the next step without running it: an OpenSpec change in each repository in scope, using that repository's OpenSpec workflow (the project's `AGENTS.md` says how to invoke it). When the task spans repositories, the change in the repository that owns the contract goes first. A bug where the code contradicts an existing spec is fixed directly, test first.

## Keeping the brief current

The brief is where the task's state lives, not the conversation. When a decision changes the scope, contract or plan, update its sections. After each step of the work, update **Estado**: what is done, the decisions taken and the next step. A session can end without warning, and the next agent starts from this file.
