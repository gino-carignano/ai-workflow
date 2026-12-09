---
name: bootstrap
description: Set up a new project, or complete an existing one, with the ai-workflow standard, applying only the changes the user picks. Idempotent. Creates or completes AGENTS.md (a project map inside a managed `<!-- ai-workflow:start -->` block, never the plugin's rules) and CLAUDE.md, ai-workflow.json, Codegraph (index kept out of git, MCP server for Claude Code and Codex), OpenSpec when no spec framework exists, missing doc templates, Next.js's version-matched agent docs, Cloudflare's security-audit skill, and on request tooling (ESLint with eslint-plugin-sonarjs, Prettier, Husky, tests, CI, secret scanning, dependency audit, Dependabot). Separates local changes from those that need a pull request in a repository. Use when the user starts a project, asks to initialize or bootstrap one, to "inicializá el workspace", or to apply what an audit found.
argument-hint: "[path] [--only local]"
---

# Bootstrap

Bring a project to the ai-workflow standard with the changes the user approves, nothing else. Running it again on the same project proposes only what is still missing.

It never commits, pushes or opens a pull request. Changes to a repository's versioned files stay in its working tree for the user to deliver under the project's rules.

## 1. Plan

```bash
python3 -I <this skill's folder>/../../scripts/bootstrap.py plan <path, default: the current folder>
```

It returns the project's `kind` and two lists:

- `actions`: each with an `id`, a `kind` (`write` files with a diff `preview`, `command` with the command it runs, `agents` for the AGENTS.md block, `agent` for tooling you set up yourself in step 4), a `group` (`local`: stays on this machine; `repo`: changes a versioned file of the repository named in `repo`) and the files it touches;
- `skipped`: what was left out, with the reason.

No actions → say the project is up to date, list `skipped`, and stop.

The `config` action is skipped when any repository lacks a GitHub remote or the owners differ; the skipped reason names the affected repositories. Codegraph exclusions use Git's exclude path, including in worktrees.

For `command` actions, check the tool exists (`command -v codegraph`, `command -v openspec`, `command -v npx`). A missing one: keep the action and mark it "falta instalar <tool>" (OpenSpec: `npm i -g @fission-ai/openspec`; Codegraph: its own installer, see its documentation).

## 2. Show it and wait

In the user's language, numbered, in two groups:

```
Locales (no tocan ningún repo)
 1. Índice de Codegraph en casino-back, fuera de git (.git/info/exclude)
 2. Servidor MCP de Codegraph para Claude Code (.mcp.json)
 3. AGENTS.md del workspace: mapa del proyecto en el bloque ai-workflow

Cambian archivos versionados (implican PR)
 4. casino-back · docs/architecture.md (plantilla)
 5. casino-back · ESLint con eslint-plugin-sonarjs
 …

Salteado: NestJS detectado, no hay una skill de Nest confiable para instalar.
```

Show the diff of `config` and of every `agents-block` action: those are the ones the user must read. For the rest, the title and files are enough; show a diff when asked.

Then stop and wait for the choice: numbers (`1,3,5`), `locales`, `todos` or `ninguno`. With `--only local`, propose the local group alone. Never apply anything without an answer.

## 3. Apply

Map the chosen numbers to their ids and run:

```bash
python3 -I <this skill's folder>/../../scripts/bootstrap.py apply <path> <id>...
```

It applies commands first, then files, then the AGENTS.md blocks (built last, so they list the docs this run created), and returns each id with `done`, `failed` (with the error) or `agent`. A failed command or follow-up write is reported and the remaining chosen actions continue. An id that is no longer in the plan (someone changed the project meanwhile) makes it apply nothing: plan again and show the new list.

What it guarantees: existing files are never overwritten. AGENTS.md changes only inside `<!-- ai-workflow:start -->…<!-- ai-workflow:end -->`. JSON and TOML only gain the missing keys. `.codegraph/` is kept out of git in `.git/info/exclude`, never in the repository's `.gitignore`.

The AGENTS.md block holds only what the plugin cannot know about this project: where its docs are, its spec framework, its stack and repositories. A GitHub wiki cloned next to the repositories (`<repo>.wiki`) is part of the project as its functional docs: the workspace block names it, and it gets no code action (Codegraph, OpenSpec, templates, tooling) and no entry in `github.repos`, which the skills search for issues and pull requests. How the project uses it (the source every task is checked against, or docs that grow with each development) is a project rule: write it outside the block. Never put the plugin's rules there: every teammate has the plugin, and a second copy would drift.

## 4. Tooling (`agent` actions)

These depend on the project, so you set them up, one action at a time, in the repository it names:

- Use the package manager of the lockfile and the project's existing config style. Read `package.json` and the existing configs first; extend them, don't replace them.
- After each one, run what it adds (`lint`, `format:check`, the test command) and show the diff and the result.
- If the new check fails on existing code (for example ESLint or sonarjs report errors), don't fix the code: report how many and where, and ask whether to keep the rule as an error, lower it to a warning, or leave the action out. Fixing existing code is another task.

| Action | What to set up |
|---|---|
| `eslint` | ESLint with a flat config (`eslint.config.mjs`) for the stack: `eslint-config-next` for Next.js, `typescript-eslint` for NestJS or plain TypeScript; a `lint` script |
| `sonarjs` | `eslint-plugin-sonarjs` with its recommended config in the ESLint config: it brings Sonar's checks without a Sonar server |
| `prettier` | Prettier with a minimal `.prettierrc.json`, `eslint-config-prettier`, and `format` / `format:check` scripts |
| `husky` | Husky (`prepare` script), lint-staged on pre-commit, typecheck and tests on pre-push (only the scripts that exist), commitlint with `@commitlint/config-conventional` on commit-msg |
| `tests` | The stack's test runner when there is none (Jest for NestJS, Vitest otherwise) and a `test` script that runs it, so the merge gate runs the tests too. No placeholder test: the first test comes with the first behavior |
| `ci` | `.github/workflows/ci.yml` on pull requests: install with the frozen lockfile, lint, typecheck, `format:check`, tests, build and `<pm> audit --prod --audit-level=high`, each only if the script exists |
| `secret-scan` | A CI job that runs the gitleaks CLI on the pull request (the gitleaks GitHub Action needs a paid license for organization repositories). A `.gitleaksignore` only for verified false positives |
| `dependency-audit` | The `<pm> audit --prod --audit-level=high` step in the existing CI |

## 5. Close

Plan again and report, in the user's language:

- what was applied, what failed and why, and what is left (still in the plan, not chosen);
- for each repository with `repo` changes: they are uncommitted in its working tree, and delivering them is a branch and a pull request under the project's rules, each step with the user's approval;
- for Codegraph: the MCP servers load in the next session of Claude Code or Codex.

Suggest `audit` for what bootstrap does not cover (a long AGENTS.md, a rule written in two places, competing spec folders).
