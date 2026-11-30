# Review procedure

How `review` and `pr-review` run the reviewer, so both read a change the same way. What the reviewer checks is in `quality-criteria.md`, next to this file.

## 1. Pick the reviewer

The agent that wrote the code never reviews it alone.

- The configured `reviewer` option, which the calling skill states, when set and not an unexpanded placeholder: `codex` or `claude`.
- Otherwise `auto`: run `skills/review/detect-codex.sh` (in the plugin). A path → Codex. Nothing → Claude.
- `codex` when Codex is not installed: say so and use Claude.

**Codex model.** When the reviewer is Codex, pipe the change's diff (the same diff the prompt names) into `scripts/complexity.py <repo>` and use its `models.codex`. It returns the level, the models and the reasons: the deep model for changes that touch the critical paths or patterns of the project's `complexity` config (concurrency and database transactions, authentication and permissions, migrations, infrastructure), the standard one for everything else. A null model means the project configures none: Codex uses its own default.

State in one line which reviewer runs, with which model, and why.

## 2. The prompt

Write it to a temp file. It holds only this, with the placeholders filled in:

```text
Review the change below for defects. Do not edit files, commit or push.

Get the change with: <diff commands>

Read these criteria first and apply them:
- <absolute paths of the repository's reviewCriteria files>
- <absolute path of quality-criteria.md>, sections 1 to 5

For every operation the change adds or alters, build the edge-case matrix of section 3 and check each combination that can happen.
<only when security applies: also apply the security-audit skill in guidance mode to <files>: no full audit, no output files>
<only in a later round: this is a later round; apply section 6 and only review <files and lines changed since <commit>>>

Return raw findings only, in the format of section 5, within the budget of section 4. No recommendation of which to fix, no message to the user.
```

Never add your own opinion of the change: the point is a read that is not anchored on yours.

**Security applies** when the change touches authentication, permissions, tenant or scope isolation, secrets, untrusted input, or file and command execution, unless the `security` option the calling skill states is `off` or the skill is missing (`scripts/external-skills.sh status security`).

## 3. Run it

- **Codex**, from the repository root, read-only, stdin closed, with a long timeout (it can take several minutes):

  ```bash
  "<codex path>" exec -C <repo root> -s read-only -m "<model>" -o "<tmp dir>/review.md" - < "<tmp dir>/review-prompt.md" > "<tmp dir>/review.log" 2>&1
  ```

  Leave `-m` out when the model is null.

  Add `--skip-git-repo-check` when the root is not a git repository. Check the log a few seconds after starting. When you are Codex yourself, still run it as a separate process: a fresh session is what makes the read independent.
- **Claude**: a fresh general-purpose subagent with the same prompt.

## 4. From candidates to findings

The reviewer's output is candidate findings, not the report. You write the report, whoever reviewed:

1. Verify each candidate against the code. Drop what you cannot confirm.
2. Drop what fails `quality-criteria.md` section 4 (not a finding, over the 🟡 budget) and, in a later round, what section 6 excludes.
3. Merge candidates with the same root cause.
4. Complete each 🔴 and 🟠 to the format of section 5. Where the reviewer left the fix's impact thin, trace it yourself: Codegraph on the symbols the fix changes gives their callers.
