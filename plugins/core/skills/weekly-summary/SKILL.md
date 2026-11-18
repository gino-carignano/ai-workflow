---
name: weekly-summary
description: Build the user's weekly summary of work from GitHub across the project's repositories. Rolls sub-issues up into their parent story, lists work with no task (CI, GitOps, OpenSpec chores) and the next assigned stories. Short by default (one line per story with its number); pass `detailed` for a description and the per-repository state of each item. Use when the user asks for the weekly summary, "resumen semanal", or what they did this week.
argument-hint: "[detailed] [since YYYY-MM-DD] [extra item...]"
---

# Weekly summary

Run the collector once, from inside the project. It reads the repositories from the project's `ai-workflow.json` (or the git remote when there is none) and returns JSON for the current user, from Monday of this week (or `since`) to today:

```bash
python3 -I <this skill's folder>/weekly.py [YYYY-MM-DD]
```

- `stories`: parent story (repo, number, title, project status), its sub-issues and PRs. A PR maps to its task through its branch, following the project's `branchIssue` patterns. The task maps to its parent through the sub-issues API. A task with no parent is its own story.
- `untracked_prs`: PRs whose branch matches no task pattern (`ci/`, `chore/`, `docs/`).
- `next_up`: open stories assigned to the user, in a to-do status, with no PRs this week.
- `storyRepo`: the repository where stories live, when the project has one.

If the script exits with an error, show it and stop.

## Arguments

- none: short format.
- `detailed` (also `detalle`, `completo`, `explicado`): detailed format.
- `since YYYY-MM-DD`: start date. Pass it to the script.
- Any other text is an extra item the user wants added, such as work with no PR. Add it to the matching group or as its own line.

## Grouping

- One line per parent story. Never list sub-issues or PRs as separate lines.
- Group `untracked_prs` by theme, merging PRs from different repositories that share a branch or a title:
  - `ci/*` and deploy, GitOps or environment config → **Configuración de GitOps / CI**
  - `docs(openspec)` or archiving changes → **Mantenimiento de OpenSpec**
  - anything else gets a short title of what it does.
- Status icon, taken from the story's project status or its PRs:
  - ✅: `Integrated in Testing`, `Done`, closed, or every PR merged.
  - 🔄: `In Progress`, or a PR still open.
- Number: `#452` when every story is in `storyRepo` or the project has a single repository; otherwise `repo#452`. Items without a task have no number.

## Short format (default)

In the user's language. Titles only, with no extra explanation:

```
**Resumen semanal: 19/10 al 23/10**

- ✅ #548 Pausa de Caja (con motivo)
- 🔄 #452 Cierre y cuadre de Caja
- ✅ Configuración de GitOps / CI

**Próximas**
- #549 Reanudación de Caja Pausada
```

Order: stories first (done, then in progress), then the items without a task. Omit **Próximas** when `next_up` is empty. After the summary add a single line, outside the block, saying which items have no card.

## Detailed format

Same groups and order. Under each item, add:

- one or two bullets on what it delivers, in functional terms taken from the PR titles. Open a PR body only when the title is not enough.
- the state in each repository: merged with its date, or PR open pending review.

Never invent scope: if a PR title is unclear, read its body (`gh pr view <n> -R <owner>/<repo> --json body`).
