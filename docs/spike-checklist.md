# Prueba de concepto: checklist

Objetivo: confirmar con evidencia qué funciona en cada herramienta antes de migrar el resto. Se prueba en un proyecto descartable, no en uno con skills propias que se mezclen.

| # | Prueba | Cómo se verifica | Claude | Codex |
|---|---|---|---|---|
| 1 | Los manifiestos son válidos | `claude plugin validate .` y `plugins/core`; Codex: el marketplace aparece en `codex plugin marketplace list` | | |
| 2 | Instala desde el repo privado de GitHub | comandos del README | | |
| 3 | La skill aparece y se invoca | Claude: `/core:review`; Codex: `$review` o `/skills` | | |
| 4 | El hook inyecta las reglas | sesión nueva: "¿qué reglas de ai-workflow tenés?" debe citar `core rules (v0.1)` | | |
| 5 | `userConfig` llega a la skill | Claude: cambiar `reviewer` a `claude` y ver que la skill lo respeta; Codex: el placeholder sin expandir cae en `auto` | | |
| 6 | `review` usa Codex si está y Claude si no | con Codex instalado y simulando que no está (`reviewer=claude`) | | |
| 7 | Un commit nuevo llega a los usuarios | push de un cambio en `rules/core.md`; Claude: `claude plugin update core@ai-workflow`; Codex: `codex plugin marketplace upgrade` (y bump de `version` en `.codex-plugin/plugin.json`) | | |

## Resultados

Anotar acá lo que no funcionó y cómo se resolvió.
