---
name: audit
description: Audit a repository or a workspace of repositories that already exists against the ai-workflow standard and report the gaps, without changing anything. Checks stack and tooling (ESLint with eslint-plugin-sonarjs, Prettier, Husky, CI, tests), security (Cloudflare's security-audit skill, secrets out of git, dependency audit, secret scanning, dependency updates), docs by role (a short AGENTS.md that links the rest, architecture, conventions, testing strategy, decisions, glossary, functional docs, one source per rule), the spec framework in place (OpenSpec, Spec Kit or none) and the standard every project follows (OpenSpec, Codegraph, test-driven development). Each gap names the bootstrap action that fixes it and whether that change stays local or needs a pull request. Use when the user asks to audit, check or review the setup of a project or workspace, "auditá el proyecto", or before running bootstrap on an existing project.
argument-hint: "[path]"
---

# Audit

Report what a project lacks from the ai-workflow standard, so the user decides what `bootstrap` applies. This skill changes nothing: no files, no commands that write, no installs.

## 1. Facts

```bash
python3 -I <this skill's folder>/../../scripts/audit.py <path, default: the current folder>
```

It returns JSON: the `kind` (`workspace`, `repo` or `empty`), the root's `AGENTS.md` facts, the Codegraph MCP servers the root declares, the security skill's state and, for each repository, its stack, package manager, tooling (ESLint and whether its config loads `sonarjs`, Prettier, Husky hooks with their commands, CI files and the steps they run), tests, `AGENTS.md`, docs by role, spec framework, Codegraph index, security and the skills copied into the repository. Everything below starts from that JSON; read files only where a step says so.

## 2. Judgment

What the script cannot decide. Grep and read headings, never whole folders.

- **AGENTS.md is short and links.** Over about 6 KB, or sections that write rules out instead of pointing to the doc that holds them, is ⚠️. Read its headings to tell which.
- **No rule of the plugin restated.** Every teammate has the ai-workflow plugin, so a project file that repeats one of its always-on rules (the rules in this session's context) is a second copy that will drift: ⚠️ for each line in `coreRuleOverlap`, and for any other you see while reading headings.
- **One source per rule.** For the project's own rules (commit format, branch naming, layering, how a functional doc is written) grep `AGENTS.md`, `docs/`, `openspec/config.yaml` and `CONTRIBUTING.md`. The same rule written in two places, or two copies of a file across repositories that already differ, is ⚠️ with every place.
- **Specs.** OpenSpec and Spec Kit together, or another folder of plans or specs next to `openspec/` (visible in the top-level listing), compete: ⚠️, the user picks one. Never suggest adding a framework next to an existing one.
- **Stack skills.** `next-best-practices` copied into a repository is retired upstream (Vercel moved that guidance into the Next.js package): ⚠️, its copy no longer gets updates. A Next.js before 16.3 without the `nextjs-agent-rules` block needs the `agents-md` codemod. NestJS has no vetted skill: say so, it is not a gap.
- **Tests.** A test runner without a `test` script is a gap: the merge gate and CI run nothing (`tests:<scope>`).
- **Wiki.** `wikis` lists the GitHub wiki clones next to the repositories: they are the project's functional docs, not repositories to audit. Report whether AGENTS.md says how the project uses its wiki (the source tasks are checked against, or docs that grow with each development).
- **Codegraph.** An index without an MCP server for Claude Code (`.mcp.json`) or Codex (`.codex/config.toml`) is only half set up. `stale` means the last commit is more than a day newer than the index.
- **Security.** `trackedEnvFiles` lists tracked environment files, and secret scanning counts when CI or a Husky hook runs gitleaks or trufflehog; configuration files alone do not count. Gaps here are 🔴 when a secret is exposed (`trackedEnvFiles`, `.env` not ignored) and ⚠️ otherwise (no dependency audit in CI, no secret scanning, no Dependabot or Renovate, the security skill missing or `off`).

## 3. Report

In the user's language. Paths relative to the root. No section that does not apply.

```
Audit · <root name> (<kind>, <n> repos) · ai-workflow.json ✅ | ❌

Estándar        <repo>                      <repo>
OpenSpec        ✅ <schema>, <n> specs      ❌ ninguno
Codegraph       ✅ índice <fecha> · MCP Claude ✅ Codex ⚠️
TDD             ✅ <runner>, <n> tests, pre-push test, CI test

Tooling         ESLint · sonarjs · Prettier · Husky (qué corre cada hook) · CI (pasos)
Seguridad       skill de Cloudflare · .env fuera de git · auditoría de dependencias · secretos · Dependabot/Renovate
Docs por rol    AGENTS.md (tamaño) · arquitectura · convenciones · testing · decisiones (registros) · glosario · funcionales
```

Then the gaps, numbered, most severe first:

| # | Dónde | Brecha | Arreglo | Grupo |
|---|---|---|---|---|
| A1 | <repo> | what is missing or wrong, with the evidence (`path:line`) | `bootstrap`: `<action id>` · or "manual: <what a person does>" | local · PR en <repo> |

The `Arreglo` column uses the ids of `bootstrap` (`agents-block:<scope>`, `claude-md:<scope>`, `config`, `codegraph:<scope>`, `exclude-codegraph:<scope>`, `mcp`, `codex-mcp`, `openspec:<scope>`, `docs:<scope>:<role>`, `next-agents-md:<scope>`, `security-skill`, `dependabot:<scope>`, `gitignore-env:<scope>`, and the tooling ones `eslint`, `sonarjs`, `prettier`, `husky`, `tests`, `ci`, `secret-scan`, `dependency-audit` with `:<scope>`), where `<scope>` is the repository's folder (`.` for the root). Judgment gaps (a long AGENTS.md, a rule in two places, competing spec folders) are manual: say exactly what to move or delete.

The `Grupo` column says whether the fix stays on this machine (`local`) or changes a versioned file of a repository (`PR en <repo>`), so the user can fix only what needs no pull request.

End with one line on what was not checked (the content and freshness of the docs, coverage thresholds, what a reusable CI workflow does inside) and the next step: `bootstrap`, naming the gaps it would fix. Do not run it.
