# Diseño: `core:deliver`, de la tarea al PR listo para merge

> **Desactivado.** `deliver` y el merge gate no se usan; están guardados en `plugins/core/disabled/` (ver su README).

Estado: implementado en 0.8.0 junto con el merge gate (2026-11-25), sin piloto todavía. Los tests del orquestador simulan los agentes; el comportamiento de cada etapa depende de las skills que llama.

## Objetivo

`/core:deliver <repo>#<n>` toma una tarea refinada y termina con uno o dos PRs (back y front) que tienen su veredicto de merge gate: ✅ listo para merge, o 👀 con qué mirar exactamente. Entre el comando y el veredicto no hay preguntas, salvo las **excepciones** de la sección 4, que cortan el flujo y avisan.

Lo que no hace: mergear, archivar el change de OpenSpec (va después del merge), tocar `develop`/`main`, bases compartidas, la wiki o ramas y PRs de otros.

## 1. Dónde corre

| Opción | Pros | Contras | Uso |
|---|---|---|---|
| **Workflow tool en la sesión de Claude Code** | Determinista (loops, condiciones, paralelo), reanudable (`resumeFromRunId`), corre en segundo plano, ve el entorno local (Postgres, Codex, Codegraph) | La laptop y la sesión tienen que seguir abiertas | **v1** |
| `claude -p` headless por tarea, lanzado por un script o `/loop` | No necesita chat; cola de tareas | Más armado propio para estado y reintentos | v2, para la cola |
| Nube (`/schedule`, Projects) | Corre con la laptop cerrada | La evidencia necesita el back y Postgres locales; habría que replicar el entorno en la nube | Más adelante |

La skill `core:deliver` es un orquestador fino: arma los argumentos y llama al Workflow tool con el script del plugin (`skills/deliver/deliver.workflow.js`). Lanzar la skill es la opción explícita por la orquestación multiagente que el Workflow tool exige.

## 2. Etapas

Cada etapa es uno o más `agent()` con salida por esquema (JSON). El estado vive en el brief (`.tasks/<repo>-<n>.md`, sección Estado) y en `tasks.md` del change, como hoy: si la sesión se corta, `core:catch-up` o un `resumeFromRunId` siguen desde ahí.

```
Intake ─► Brief ─► Plan ─► Spec back ─► Build back ─► Review back ─► PR back ─► Gate back ─┐
                            │                                                              ├─► Reporte
                            └─► Spec front ─► Build front ─► Review front ─► PR front ─► Gate front ─┘
```

El front arranca cuando la spec del back está cerrada (el contrato ya existe) y corre en paralelo con la implementación del back. Su evidencia usa el head del PR del back (la skill `evidence` ya lo contempla).

| # | Etapa | Qué hace | Reusa | Sale con |
|---|---|---|---|---|
| 0 | Intake | Resuelve la issue, la historia, las hermanas y el repo; si ya hay brief, ramas o PRs, retoma desde la última etapa hecha | `aiw_config.py`, brief | tarea, alcance, punto de reanudación |
| 1 | Brief | `task` en modo autónomo: escribe el brief sin frenar | `task` | veredicto funcional, dudas abiertas, contrato, casos borde |
| 2 | Plan | Sub-issues `[Backend]`/`[Frontend]` si la tarea es historia, Project 16 (`In Progress`), ramas con `gh issue develop`, un worktree por rama en `.worktrees/<repo>-<n>` | convenciones de AGENTS.md | ramas y worktrees |
| 3 | Spec | El change de OpenSpec de cada repo (back primero, mismo id). Después, **un crítico independiente** (otro agente, contexto limpio) chequea: cada criterio y cada fila de Casos borde tiene escenario y tarea RED, el diseño respeta los criterios del repo y el contrato coincide con el brief. Hasta 2 rondas de corrección | `opsx-back`, `/opsx:*` | change completo y criticado |
| 4 | Build | Aplica `tasks.md` por grupos, con TDD estricto (RED verificado antes de GREEN). Commit por grupo. Corre los comandos `gate.verify` del repo al terminar cada grupo | `openspec-apply-change`, `opsx-back apply` | rama con commits, verificación verde |
| 5 | Review | `review --base develop` con Codex. Corrige solo todos los 🔴/🟠 y los 🟡 que no empeoran el diseño, cada uno con su test de regresión primero. Hasta 3 rondas; los hallazgos que se discuten en vez de corregirse quedan anotados para el gate (👀) | `review` | rama limpia |
| 6 | PR | Push, PR con el template completo, la línea `Tarea:`, `--assignee @me`, enlazado a la issue | template del repo | PR abierto |
| 7 | Gate | `pr-review --comment` en modo autónomo: publica la revisión y el veredicto sin pedir el "sí". Si da ❌, vuelve a la etapa 5 con esos hallazgos (máximo 2 veces) | `pr-review`, `evidence` | ✅ / 👀 / ❌ |
| 8 | Reporte | Actualiza el brief (Estado), mueve las cards, avisa (notificación) con links y veredictos | — | resumen |

## 3. Cambios en las skills existentes

Un solo flag nuevo, `--auto`, que pasa el orquestador y que en uso interactivo nadie usa:

- `task --auto`: no frena en el paso 6; devuelve el veredicto funcional y las dudas como datos.
- `review --auto`: corrige sin preguntar, con la regla de la etapa 5.
- `pr-review --auto`: publica sin pedir el "sí" (solo PRs creados por `deliver` para la tarea en curso).
- Los workflows de OpenSpec ya avanzan artefacto por artefacto; en modo autónomo los encadena el orquestador y la revisión de cada artefacto la hace el crítico de la etapa 3.

## 4. Excepciones: cuándo corta y avisa

Corta (notificación más un resumen en el brief, con lo que falta para seguir) cuando:

1. El veredicto funcional no es ALINEADA, o el brief tiene dudas abiertas.
2. El alcance real excede la tarea: otro módulo, una migración que la tarea no menciona, un cambio de contrato que la historia no pide.
3. El crítico de la spec no aprueba después de 2 rondas.
4. Un test RED no falla por la razón esperada, o un GREEN no sale, después de 3 intentos en la misma tarea.
5. El review no converge en 3 rondas, o el gate da ❌ después de 2 vueltas de corrección.
6. Hace falta algo prohibido: `dev:`/`prod:`, una base compartida, editar la wiki, tocar ramas ajenas, `--force` sobre algo que no creó, desactivar un hook o un test.
7. Se pasa del presupuesto de tokens de la tarea (configurable).

Reanudar después de una excepción: se resuelve (por ejemplo Fran actualiza la wiki) y `/core:deliver <repo>#<n>` sigue desde la etapa en que cortó.

## 5. Cambio de reglas

La idea: **las reglas interactivas no cambian**. `deliver` agrega un modo autónomo con una autorización explícita, cerrada y por tarea. Así no se toca el `AGENTS.md` del front, que es del equipo.

### Qué autoriza lanzar `/core:deliver <repo>#<n>`

Solo para esa tarea y solo en ramas, issues y PRs que `deliver` creó para ella:

- crear sub-issues, moverlas en el Project y crear sus ramas;
- commit y push en esas ramas (sin `--force` salvo sobre sus propios commits no publicados);
- abrir el PR, editar su descripción y publicar la revisión y el veredicto del gate.

Sigue prohibido: push a `develop`/`main`, mergear, aprobar en GitHub, cerrar issues, scripts `dev:`/`prod:`, la wiki, ramas o PRs ajenos, `--no-verify` en los hooks.

### Texto a cambiar

| Dónde | Hoy | Propuesto |
|---|---|---|
| Plugin `rules/core.md`, Git and GitHub | Cada acción que publica pide aprobación | Igual, más: "Una skill autónoma lanzada por el usuario (`deliver`) cuenta como aprobación explícita de las acciones que su documentación enumera, solo para esa tarea y sus ramas" |
| Plugin `rules/core.md`, orden de entrega | Commit y push → prueba local del usuario → PR | Interactivo: igual. Autónomo: la evidencia del gate reemplaza la prueba local; el usuario puede probar antes de mergear |
| Workspace `AGENTS.md` | "The front GitHub policy applies to both repos" | Más: "except inside `core:deliver`, whose launch is the authorization for the actions it lists" |
| `casino-front/AGENTS.md` | "pedí autorización para esa acción específica" | **Sin cambios**: lanzar `deliver` sobre una tarea es la autorización explícita de esas acciones |
| Memorias `test-locally-before-pr`, `pr-after-local-testing`, `user-pushes-front` | Siempre | Solo modo interactivo |
| `ai-development-workflow.md` del back ("revisar proposal/specs antes de continuar") | No dice quién | Sin cambios en el repo; en `deliver` revisa el crítico independiente. Conviene confirmarlo con el TL |

## 6. Aislamiento y paralelo

- Cada tarea trabaja en sus propios worktrees (`.worktrees/<repo>-<n>`): el checkout del usuario no se toca y puede seguir trabajando.
- Codegraph indexa los checkouts principales, no los worktrees: sirve para leer el código base; lo que la rama cambió se lee del worktree.
- Varias tareas en paralelo: cada una con su base de evidencia (`casino_evidence_<n>`) y sus puertos (3100 + 10·slot), o la etapa de evidencia en serie. v1: una tarea por vez; v2: cola.

## Decisiones tomadas (2026-11-25)

- La única parada de definición es la etapa 1: si la tarea no está alineada con la wiki o tiene dudas, corta y se resuelven todas ahí. Una vez alineada, no se vuelve a definir nada; si después aparece algo sin definir, es una excepción (alcance mayor), no una pregunta.
- La crítica independiente de la etapa 3 reemplaza la aprobación humana de proposal y specs.
- En modo autónomo, la evidencia del gate reemplaza la prueba local del usuario.
- Sin parada para aprobar el brief: si dio ALINEADA y sin dudas, sigue solo.
- v1: una tarea por vez, en la sesión. Back y front de una misma tarea **en serie** (back hasta su PR, después el front): la máquina no soporta dos suites de tests a la vez. Esto reemplaza el paralelo de la sección 2.

## Lecciones del piloto (casino-back#541, 2026-11-26)

- Entregas por **unidad** (una por PR), no por repo: la tarea puede partir el trabajo de un repo en sub-issues apiladas (#965 registro, #966 bloqueo). Cada unidad tiene su base; la apilada crea su rama cuando le toca (la de abajo ya está pusheada) y, si ya existe, mergea su base antes de seguir. Las unidades de un mismo change comparten una sola spec, con `tasks.md` agrupado por unidad. El merge gate acepta como base la rama de otro PR abierto.
- Un agente que muere sin resultado (límite de uso, la máquina se durmió, error de API) da `interrupted`, no `blocked`: es una pausa que se reanuda desde la caché.
- La skill copia el script a `<briefs>/.deliver/`, porque el Workflow tool solo carga scripts del workspace y el scratchpad se borra de un día para el otro.
- `caffeinate -ims` mientras corre: con la pantalla apagada macOS durmió la máquina y pausó el run.
- Cada worktree usa su propia base (copia el `.env` y apunta a `<base>_<repo>-<n>`, creada, migrada y con seed): los tests de integración del back borran la base contra la que corren, y nunca puede ser la del usuario. En el piloto el agente lo hizo solo; ahora es regla.
- El build informa las tareas pendientes con `scripts/tasks_left.py` (casillas sin tildar de las secciones de `tasks.md` que nombran la issue de la unidad), no con su propia cuenta: en el piloto la cuenta del agente iba y venía (22, 23, 18, 24…).

- El brief dio ALINEADA y el crítico aprobó una spec que **achicaba** VAL-089/PD-069 ("todas las operaciones" → "las que mueven stock"), y el gate lo mandó a 👀 como consulta para el analista. Además informó como contradicción de la wiki algo que no lo era (RF-031 dice cómo se iguala el Rack; RN-115, cómo se registra el ajuste). Ahora `task`, el crítico, el gate y la skill `wiki` del casino tratan una regla aplicada con menor alcance, otra unidad u otro actor como contradicción (DIFIERE / ❌), leen cada regla en la fuente, y siguen cómo el repositorio ya la implementa en otro lado.

## 7. Plan de implementación

1. `--auto` en `task`, `review` y `pr-review`, con sus tests de comportamiento (casos: veredicto no ALINEADA corta, dudas abiertas cortan, `pr-review --auto` rechaza PRs que no creó `deliver`).
2. `skills/deliver/SKILL.md` + `deliver.workflow.js` con las etapas 0 a 8 y las excepciones.
3. Cambio de reglas (sección 5).
4. Piloto con una tarea chica de solo back, después una de back + front.
5. v2: cola por label (`agent-ready`) en el Project 16 con `/loop` o `claude -p`.
