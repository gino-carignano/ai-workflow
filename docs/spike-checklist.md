# Prueba de concepto: checklist

Objetivo: confirmar con evidencia qué funciona en cada herramienta antes de migrar el resto. Se prueba en un proyecto descartable, no en uno con skills propias que se mezclen.

| # | Prueba | Cómo se verifica | Claude | Codex |
|---|---|---|---|---|
| 1 | Los manifiestos son válidos | `claude plugin validate .` y `plugins/core`; Codex: el marketplace aparece en `codex plugin marketplace list` | ✅ | ✅ |
| 2 | Instala desde el repo privado de GitHub | comandos del README | ✅ (SSH) | ✅ solo con URL SSH |
| 3 | La skill aparece y se invoca | Claude: `/core:review`; Codex: `$review` o `/skills` | ✅ | ✅ aparece como `core:review` |
| 4 | El hook inyecta las reglas | sesión nueva: "¿qué reglas de ai-workflow tenés?" debe citar `core rules (v0.1)` | ✅ | ✅ vía `~/.codex/AGENTS.md`, que el hook de Claude mantiene al día |
| 5 | `userConfig` llega a la skill | Claude: cambiar `reviewer` a `claude` y ver que la skill lo respeta; Codex: el placeholder sin expandir cae en `auto` | ✅ (configurado por CLI) | ✅ |
| 6 | `review` usa Codex si está y Claude si no | con Codex instalado y simulando que no está (`reviewer=claude`) | ✅ detectó el error de `sum.js` | ✅ |
| 7 | Un commit nuevo llega a los usuarios | push de un cambio en `rules/core.md`; Claude: `claude plugin update core@ai-workflow`; Codex: `codex plugin marketplace upgrade` (y bump de `version` en `.codex-plugin/plugin.json`) | ✅ `0af7ea1` → `eb282b9`, conserva la configuración | ✅ `0.1.0` → `0.1.1` |

## Resultados

- **El repo es público desde 2026-12**: las notas sobre el repo privado y la URL SSH de abajo quedan como registro de la prueba.
- **Codex clona por HTTPS sin credenciales** (2026-11-18): `codex plugin marketplace add gino-carignano/ai-workflow` falla con "Repository not found" en un repo privado. Funciona con la URL SSH: `codex plugin marketplace add git@github.com:gino-carignano/ai-workflow.git`. La alternativa es `gh auth setup-git`.
- **Codex CLI no ejecuta hooks de plugins** (codex-cli 0.164.0): `codex features list` muestra `plugin_hooks: removed`. Los hooks de usuario sí funcionan (`hooks: stable`). Solución elegida: un bloque administrado en `~/.codex/AGENTS.md`. El hook `SessionStart` del plugin en Claude lo actualiza en silencio en cada sesión (verificado el 2026-11-18: una sesión nueva de Claude creó el archivo y `codex exec` citó las reglas). Quien usa solo Codex corre `$sync`. Se descartó un hook de usuario en `~/.codex/hooks.json` porque igual pedía un paso manual por persona.
- **`userConfig` con `default` igual figura como no configurado** en Claude al instalar ("1 userConfig option not yet set"). La skill cae en `auto` igual, por la regla de placeholder vacío.
- **Una opción de texto libre en `/plugin configure` no es obvia de usar**: el valor se escribe directamente sobre la fila del campo y se guarda con "Save configuration"; Enter sobre el campo vacío cierra el formulario con "No configuration changes". Por CLI: `echo '{"reviewer":"claude"}' | claude plugin configure core@ai-workflow --values-stdin` y reiniciar la sesión. Se pasó `reviewer` a valores fijos (`options`) para que se elija de una lista.

## Etapa 1: reglas y `review` con corrección (2026-11-18)

- Reglas `v0.2` en Claude por el hook y en la copia de Codex, actualizada sola al abrir una sesión de Claude (con `.bak` de la anterior).
- La opción `language` llega como `CLAUDE_PLUGIN_OPTION_LANGUAGE` y se agrega a las reglas de las dos herramientas.
- `/core:review` con revisor `claude` sobre un `sum.js` con un error: encontró el off-by-one y otros casos reales, numeró los hallazgos y esperó. Al aprobar "1, 2, 4 y 5" escribió primero 6 tests (5 fallando por la causa esperada), después el arreglo (6 en verde), informó lo que no pudo correr (no había lint ni tipos) y no commiteó.
- Ajustes tras la prueba: el informe lo escribe siempre el agente principal (el subagente devuelve solo hallazgos), y un cambio de comportamiento sin test es al menos 🟠. Regla de TDD agregada (`v0.3`).
