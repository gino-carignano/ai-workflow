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

Codex no ejecuta hooks de plugins, así que las reglas siempre activas todavía no le llegan (ver [docs/spike-checklist.md](docs/spike-checklist.md)).

Quien no usa Codex no necesita nada más: la skill `review` usa Claude cuando Codex no está instalado.

## Qué trae

| Plugin | Contenido |
|---|---|
| `core` | Reglas siempre activas (`rules/core.md`, inyectadas por un hook al iniciar sesión) y la skill `review` |

### Configuración

`reviewer`: `auto` (por defecto: Codex si está instalado, si no Claude), `codex` o `claude`. En Claude Code se cambia desde `/config` o al habilitar el plugin.

## Estructura

```
.claude-plugin/marketplace.json      marketplace de Claude Code
.agents/plugins/marketplace.json     marketplace de Codex
plugins/core/
  .claude-plugin/plugin.json
  .codex-plugin/plugin.json
  rules/core.md                      reglas siempre activas: cortas, menos de 10.000 caracteres
  hooks/hooks.json                   SessionStart → scripts/session-context.sh
  skills/review/
```

## Desarrollo

```bash
claude plugin validate .
claude plugin validate plugins/core
```

Las skills usan el estándar común (`name` y `description` en el frontmatter) para que funcionen en las dos herramientas.
