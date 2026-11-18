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

Se cambian con `/plugin configure core@ai-workflow`: en un campo de texto el valor se escribe sobre la misma fila y se guarda con "Save configuration". Por CLI: `echo '{"language":"Spanish"}' | claude plugin configure core@ai-workflow --values-stdin`. En los dos casos, reiniciá la sesión.

### Skills

| Skill | Qué hace |
|---|---|
| `review` | Revisión independiente del diff local (Codex si está, si no un subagente de Claude). Después corrige los hallazgos que apruebes, con un test de regresión primero |
| `sync` | Copia las reglas a `~/.codex/AGENTS.md`. Claude ya lo hace solo al iniciar sesión; a mano solo hace falta si usás Codex sin Claude |

## Estructura

```
.claude-plugin/marketplace.json      marketplace de Claude Code
.agents/plugins/marketplace.json     marketplace de Codex
plugins/core/
  .claude-plugin/plugin.json
  .codex-plugin/plugin.json
  rules/core.md                      reglas siempre activas: cortas, menos de 10.000 caracteres
  hooks/hooks.json                   SessionStart → scripts/session-context.sh
  skills/review/                     revisión independiente: Codex si está, si no Claude
  skills/sync/                       copia las reglas a ~/.codex/AGENTS.md
```

## Desarrollo

```bash
claude plugin validate .
claude plugin validate plugins/core
```

Las skills usan el estándar común (`name` y `description` en el frontmatter) para que funcionen en las dos herramientas.
