# ai-workflow

Reglas y skills genéricas para trabajar con IA, distribuidas como plugin para Claude Code y Codex. Lo específico de cada proyecto (su `AGENTS.md`, su documentación) se queda en el proyecto, que puede pisar cualquier regla de acá.

> Estado: prueba de concepto. Ver [docs/spike-checklist.md](docs/spike-checklist.md).

## Instalación

### Claude Code

```bash
claude plugin marketplace add gino-carignano/ai-workflow
claude plugin install core@ai-workflow
```

El repo es privado: git tiene que poder clonarlo con tus credenciales (SSH o `gh auth setup-git`).

### Codex (opcional)

```bash
codex plugin marketplace add git@github.com:gino-carignano/ai-workflow.git
codex plugin add core@ai-workflow
```

Con un repo privado, Codex necesita la URL SSH: con `owner/repo` clona por HTTPS sin credenciales y falla con "Repository not found".

Codex no ejecuta hooks de plugins, así que las reglas siempre activas le llegan por otra vía: un bloque administrado en `~/.codex/AGENTS.md`, que Codex lee en todos los proyectos.

- **Si usás Claude Code y Codex:** no hay que hacer nada. Al iniciar cada sesión, Claude actualiza ese bloque si cambió.
- **Si usás solo Codex:** corré `$sync` después de instalar o actualizar el plugin.

Solo se toca el bloque entre `<!-- ai-workflow:core:start -->` y `<!-- ai-workflow:core:end -->`, y antes de cambiar el archivo se guarda una copia `.bak`.

Quien no usa Codex no necesita nada más: la skill `review` usa Claude cuando Codex no está instalado.

## Qué trae

| Plugin | Contenido |
|---|---|
| `core` | Reglas siempre activas (`rules/core.md`: en Claude las inyecta un hook al iniciar sesión, en Codex las copia ese mismo hook o la skill `sync`) y la skill `review` |

### Configuración

| Opción | Valores |
|---|---|
| `reviewer` | `auto` (por defecto: Codex si está instalado, si no Claude), `codex` o `claude` |
| `language` | Idioma de las respuestas, por ejemplo `Spanish (rioplatense, voseo)`. Vacío: el idioma en que escribís |
| `security` | `auto` (por defecto: instala y mantiene la skill de seguridad de Cloudflare, y las revisiones la usan) u `off` |
| `ponytail` | `auto` (por defecto: instala Ponytail fijo en un tag, suma sus reglas a las siempre activas y enlaza `/ponytail-review` y `/ponytail-audit`) u `off` |

Se cambian con `/plugin configure core@ai-workflow`: en un campo de texto el valor se escribe sobre la misma fila y se guarda con "Save configuration". Por CLI: `echo '{"language":"Spanish"}' | claude plugin configure core@ai-workflow --values-stdin`. En los dos casos, reiniciá la sesión.

### Skills

| Skill | Qué hace |
|---|---|
| `review` | Revisión independiente del diff local o de la rama completa (`--base`), con los mismos criterios y el mismo procedimiento que `pr-review` (Codex si está, si no un subagente de Claude). Si hay brief de la tarea, verifica sus criterios de aceptación y sus casos borde. Después corrige los hallazgos que apruebes, con un test de regresión primero |
| `sync` | Copia las reglas a `~/.codex/AGENTS.md`. Claude ya lo hace solo al iniciar sesión; a mano solo hace falta si usás Codex sin Claude |
| `task` | Arma el brief de una tarea (issue, alcance, estado, contexto, contrato, chequeo funcional, casos borde y criterios de review que aplican) y se detiene para que lo apruebes. El brief guarda el estado para retomar |
| `pr-review` | Revisa un PR de cualquier repo del proyecto contra su tarea, su spec y los criterios del repo, verifica el head en un worktree limpio, junta evidencia (capturas, llamadas a endpoints) y da un veredicto de merge gate (✅ listo, 👀 revisión humana, ❌ cambios) como label y commit status; publica solo con tu confirmación. Seguimiento incremental, impacto en otros repos, `--signoff` para cerrar un 👀, mergear solo si lo pedís |
| `deliver` | Lleva una tarea refinada de la issue a PRs con veredicto de merge gate sin frenar: brief (corta solo si no está alineada o tiene dudas), sub-issues y ramas, OpenSpec revisado por un crítico independiente, TDD, review y correcciones, PR y gate con evidencia, en worktrees propios. Una tarea por vez, repos en serie. Solo Claude Code (usa el Workflow tool). Diseño en `docs/deliver-design.md` |
| `weekly-summary` | Resumen semanal desde GitHub, agrupado por historia |
| `catch-up` | Retoma lo que dejó la otra IA (Claude o Codex): brief, tareas de OpenSpec, git y el log de su sesión |
| `audit` | Revisa un repo o un workspace ya armado contra el estándar y lista las brechas sin tocar nada: tooling (ESLint con sonarjs, Prettier, Husky, CI, tests), seguridad, docs por rol (`AGENTS.md` corto que enlaza, una sola fuente por regla), framework de specs y el estándar (OpenSpec, Codegraph, TDD). Cada brecha dice qué acción de `bootstrap` la arregla y si es local o implica PR |
| `bootstrap` | Arma un proyecto nuevo o completa uno existente con lo que elijas, ítem por ítem, separando lo local de lo que implica PR en un repo. Idempotente. Ver [Inicializar un proyecto](#inicializar-un-proyecto-audit-y-bootstrap) |

### Criterios de calidad: uno solo para desarrollar y revisar

`references/quality-criteria.md` es la misma vara para las dos etapas, sumada a los `reviewCriteria` de cada repo:

- **Desarrollo:** las reglas siempre activas (sección "Definition of done") lo nombran con su ruta. `task` arma con él la matriz de casos borde y los criterios que aplican a la tarea; cada caso pasa a un escenario de la spec y a un test RED.
- **Merge gate:** `pr-review` no aprueba en GitHub (el autor no puede aprobarse a sí mismo): publica un label y un commit status `ai/merge-gate` sobre el head. El status queda atado al commit, así que cualquier push lo invalida hasta la próxima revisión. Para que sea obligatorio, branch protection del repo exige ese status. Las condiciones están en `references/merge-gate.md`.
- **Review:** `review` y `pr-review` corren el mismo procedimiento (`references/review-procedure.md`): mismo reviewer, mismo prompt, misma escala. `review` además contrasta el diff con los criterios de aceptación y los casos borde del brief. `pr-review` vuelve a verificar los criterios contra el issue y la fuente funcional, y suma lo que un review local no ve: impacto en otros repos y CI.
- **Hallazgos:** cada 🔴/🟠 trae el arreglo completo y su impacto (callers, roles, estados, contrato, tests y docs que toca). Un solo hallazgo por causa raíz. Como máximo 3 🟡.
- **Rondas siguientes:** solo 🔴/🟠 en líneas que cambiaron. Lo que ya se revisó y se pasó por alto no vuelve como hallazgo nuevo.

### Agentes (solo Claude Code)

`explorer` (ubica código, Codegraph primero) y `researcher` (busca en la documentación). Son de solo lectura y usan un modelo rápido.

## Skills externas

`scripts/external-skills.sh` instala las skills de terceros sin copiarlas en el plugin. La lista está en `scripts/external-skills.conf`: una entrada sin versión sigue su repo y se actualiza una vez por día; una con versión queda fija en ese tag y solo se usa si apunta al commit anotado. Las clona en `~/.local/share/ai-workflow/`, las enlaza en `~/.claude/skills/` y `~/.codex/skills/` y nunca pisa una skill que instalaste por tu cuenta. En Claude Code lo corre el hook de inicio de sesión, en segundo plano; con Codex solo, `$sync`. Estado: `scripts/external-skills.sh status`.

### Seguridad

Las revisiones usan [`security-audit`](https://github.com/cloudflare/security-audit-skill), de Cloudflare (MIT). No está copiada en el plugin, para que siga las actualizaciones de su repo:

- `review` y `pr-review` la aplican en modo guía cuando el diff toca autenticación, permisos, aislamiento entre clientes o salas, secretos, entrada no confiable o ejecución de archivos y comandos. Nunca corren la auditoría completa ni generan archivos.
- La auditoría completa (varias fases y muchos subagentes) se pide a mano: "security audit this codebase". Conviene con perfil `quick` y alcance acotado.
- Para no usarla: opción `security` en `off`.

### Ponytail

[Ponytail](https://github.com/DietrichGebert/ponytail) (MIT) empuja a la solución completa más chica: reusar lo que hay, nada que nadie pidió, sin recortar validación, seguridad ni manejo de errores.

- Fija en un tag (`v5.3.3`): sus reglas entran al contexto de cada sesión, así que una versión nueva se sube a mano en `external-skills.conf` después de leer el diff.
- Sus reglas compactas se suman a las reglas siempre activas (también en la copia de Codex), seguidas de las excepciones de `rules/ponytail-overrides.md`: TDD estricto, sin comentarios `shortcut:`, y los criterios de calidad siguen valiendo.
- Enlaza `/ponytail-review` (revisión del diff que lee también el código que rodea al cambio) y `/ponytail-audit` (el repo entero, priorizado). Son complementarias: el gate sigue siendo `review` / `pr-review`.
- No instala el plugin de Ponytail (sus hooks, el panel de costos y los niveles `lite`/`ultra`). Si lo querés, instalalo aparte y poné esta opción en `off` para no duplicar las reglas.
- Para no usarla: opción `ponytail` en `off`.

## Inicializar un proyecto: `audit` y `bootstrap`

`audit` informa y `bootstrap` aplica lo que elegís. Los dos se apoyan en `scripts/audit.py`, que junta los hechos (stack, tooling, docs, specs, Codegraph, seguridad) de un repo, de un workspace con varios repos o de una carpeta vacía.

El plan de `bootstrap` separa dos grupos, para que puedas aplicar solo lo que no toca los repos (por ejemplo Codegraph y los archivos del workspace, sin Husky ni ESLint):

| Grupo | Acciones |
|---|---|
| Locales | `AGENTS.md` y `CLAUDE.md` del workspace, `ai-workflow.json` (desde los remotos y los scripts de `package.json`), índice de Codegraph (fuera de git con `.git/info/exclude`), servidor MCP de Codegraph en `.mcp.json` y `.codex/config.toml`, skill de seguridad de Cloudflare |
| Implican PR | `AGENTS.md` y `CLAUDE.md` de cada repo, `openspec init` (solo si no hay otro framework de specs), plantillas de docs faltantes (`templates/docs/`), docs de Next.js por versión (`@next/codemod agents-md`, antes de 16.3), Dependabot, `.env` en `.gitignore`, y el tooling: ESLint, `eslint-plugin-sonarjs` (las reglas de Sonar sin servidor Sonar), Prettier, Husky, runner de tests, CI, escaneo de secretos y auditoría de dependencias |

- Nunca pisa un archivo: en `AGENTS.md` solo toca el bloque `<!-- ai-workflow:start -->…<!-- ai-workflow:end -->`, y en JSON y TOML solo agrega lo que falta. Correrlo dos veces no cambia nada la segunda vez.
- El bloque lleva el mapa del proyecto (docs, specs, stack, repos), nunca las reglas del plugin: todos tienen el plugin y una segunda copia se desactualizaría. `audit` marca las líneas de un `AGENTS.md` que repiten una regla del plugin.
- Skills de stack: `next-best-practices` ya no existe (Vercel la pasó al paquete de Next.js: docs en `node_modules/next/dist/docs/` y un bloque que `next dev` escribe en `AGENTS.md` desde 16.3). Para NestJS no hay una skill confiable; `audit` lo informa.
- Una wiki de GitHub clonada junto a los repos (`<repo>.wiki`) es parte del proyecto como su documentación funcional: el mapa la nombra, pero no recibe acciones de código ni entra en `github.repos` (no tiene issues ni PRs). Cómo la usa el proyecto (fuente de verdad o docs que crecen con cada desarrollo) va en el `AGENTS.md`, fuera del bloque.
- No commitea: los cambios a los repos quedan en su working tree, para entregarlos con una rama y un PR.

## Configuración del proyecto: `ai-workflow.json`

Lo que las skills no pueden deducir. Va en la raíz del proyecto (en un workspace con varios repos, en la carpeta que los contiene). Sin este archivo, las skills deducen owner y repo del remoto de GitHub.

```json
{
  "github": { "owner": "mi-org", "repos": ["backend", "frontend"], "storyRepo": "backend", "project": 16 },
  "branchIssue": [
    { "pattern": "^(\\d+)-fe-", "repo": "backend" },
    { "pattern": "^(\\d+)-" }
  ],
  "briefs": ".tasks",
  "repos": {
    "backend": { "path": "backend", "reviewCriteria": ["docs/code-review.md"] },
    "frontend": { "path": "frontend", "reviewCriteria": ["docs/code-review.md"] }
  },
  "functionalCheck": "wiki",
  "gate": { "baseBranches": ["develop"], "maxLines": 800 }
}
```

Cada repo suma su parte del merge gate en `repos.<repo>.gate` (ver `references/merge-gate.md`):

```json
"gate": {
  "verify": ["pnpm install --frozen-lockfile --prefer-offline", "pnpm lint", "pnpm test"],
  "sensitive": [{ "reason": "migración", "paths": ["src/db/migrations/*"] }],
  "evidence": { "skill": "evidence", "when": ["src/app/*"], "dir": "screenshots", "publish": "local" }
}
```

| Campo | Para qué |
|---|---|
| `github.repos`, `storyRepo`, `project` | Dónde buscar issues y PRs, dónde viven las historias, qué board leer |
| `branchIssue` | Cómo sacar el issue de una rama: el primer patrón que coincide da el número y, si lo indica, el repo |
| `briefs` | Carpeta de los briefs de `task` |
| `repos.<repo>.path`, `reviewCriteria` | Carpeta local de cada repo y los documentos con sus criterios de review |
| `functionalCheck` | Skill del proyecto que valida contra la fuente funcional (opcional) |
| `complexity` | Un solo criterio de complejidad para Claude y Codex: un cambio es `deep` cuando toca una ruta `sensitive` del gate cuyo motivo está en `deepWhen`, o sus líneas cambiadas coinciden con `deepPatterns` (transacciones, locks); si no, `standard`. Lo decide `scripts/complexity.py`, sobre el diff (`review`, `pr-review`, correcciones) o sobre los archivos que planea el brief (`task --paths`) |
| `models.claude`, `models.codex` | Modelo de cada herramienta por nivel: `standard` y `deep`, por ejemplo `sonnet`/`opus` y `gpt-6.1-terra`/`gpt-6.1-sol`. Codex lo recibe solo en `review` y `pr-review`. El de Claude lo recomienda el brief de `task` y lo cambiás vos (`/model`), porque una sesión no cambia su propio modelo. Sin esto, cada herramienta usa su modelo por defecto. La sección `codex` anterior (`models`, `deepWhen`, `deepPatterns`) se sigue leyendo |
| `deliver.models` | Modelo de las etapas de `deliver` que ejecutan un plan ya aprobado (`implement`: preparar una rama apilada, build, abrir el PR, corregir lo del gate), por ejemplo `sonnet`. Brief, spec, crítico, review y gate siguen con el modelo de la sesión. Sin esto, todo usa el de la sesión |
| `gate` (raíz y por repo) | Merge gate de `pr-review`: `verify` (comandos sobre el head), `sensitive` (rutas que piden revisión humana, con motivo), `evidence` (skill del proyecto que toma capturas o llama endpoints, `when` qué archivos la disparan, `dir`, `publish` `local` o `branch` con `branch`), `maxLines`, `baseBranches`, `labels`, `statusContext` (default `ai/merge-gate`) y `approve` (`label` o `github`). Lo del repo pisa lo de la raíz |

Las convenciones escritas (cómo se nombran los issues, dónde está cada doc) siguen en el `AGENTS.md` del proyecto, que las skills leen.

## Estructura

```
.claude-plugin/marketplace.json      marketplace de Claude Code
.agents/plugins/marketplace.json     marketplace de Codex
plugins/core/
  .claude-plugin/plugin.json
  .codex-plugin/plugin.json
  rules/core.md                      reglas siempre activas: cortas, menos de 10.000 caracteres
  references/                        criterios de calidad y procedimiento de review, compartidos por task, review y pr-review
  hooks/hooks.json                   SessionStart → scripts/session-context.sh
  skills/review/                     revisión independiente: Codex si está, si no Claude
  skills/sync/                       copia las reglas a ~/.codex/AGENTS.md
  skills/task, pr-review, deliver, weekly-summary, catch-up/
  skills/audit, bootstrap/              brechas contra el estándar, e inicialización ítem por ítem
  scripts/audit.py, bootstrap.py       hechos del proyecto, y plan y aplicación del bootstrap
  templates/                           AGENTS.md y plantillas de docs que usa bootstrap
  agents/                            explorer, researcher
  scripts/aiw_config.py              busca y resuelve ai-workflow.json
  scripts/external-skills.sh         instala skills de terceros (external-skills.conf): security-audit, Ponytail
  rules/ponytail-overrides.md        dónde las reglas del plugin pisan a Ponytail
```

## Desarrollo

```bash
claude plugin validate .
claude plugin validate plugins/core
```

Las skills usan el estándar común (`name` y `description` en el frontmatter) para que funcionen en las dos herramientas.
