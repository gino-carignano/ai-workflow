# Review templates

What `pr-review` posts on GitHub, in each of the three moments of a pull request's conversation. The repository's review criteria can bring their own templates; when they don't, these are used word for word: same sections, same order, same icons. Fill the `<…>` placeholders and drop the sections marked *(only when …)* when they don't apply. Text goes in the project's language; the headings below are in Spanish.

| Moment | Who runs it | What it posts |
|---|---|---|
| 1. First review | the reviewer | [A. Review summary](#a-review-summary) + [B. Inline finding](#b-inline-finding) per 🔴/🟠 |
| 2. Author reply | the pull request's author, after fixing and pushing | [C. Thread reply](#c-thread-reply) per finding + [D. Author reply comment](#d-author-reply-comment) |
| 3. Follow-up | the reviewer, after the author's reply | [C. Thread reply](#c-thread-reply) per finding that changed + [E. Follow-up summary](#e-follow-up-summary) + B per new 🔴/🟠 |

The local preview shows exactly what would be posted, rendered with these same templates, followed by one line: what gets posted (N inline comments, M replies, one summary).

## Icons

Two scales, never mixed:

| Severity of a finding, and the verdict | Status of a finding or criterion |
|---|---|
| 🔴 blocks: breaks behavior, security or data, or misses a criterion | ✅ resolved / met |
| 🟠 important: will cause trouble soon | ◐ partly resolved |
| 🟡 suggestion: an improvement with a concrete payoff | ❌ pending / not met |
| 🟢 nothing open: ready to merge as far as this review goes | 💬 answered: closed by a reason, or still being discussed |
| | ❓ can't verify from the code · ↗ belongs to another task · 🆕 new in this round |

The verdict takes the color of the worst open finding: 🔴 if any 🔴, otherwise 🟠, otherwise 🟡, otherwise 🟢.

## Two readers

Every finding is written for two readers, in this order:

- **🧭 Qué pasa**, for a person who doesn't know the code (a developer from another area, QA, the product owner): what a user or the business sees, in which situation (role, state, data), with one concrete example. No file names, symbols or jargon.
- **🔧 Detalle técnico**, for whoever fixes it, person or agent: the cause, the complete fix, its impact, the criterion.

Summaries follow the same idea: they open with a plain-words paragraph and leave the technical detail in the tables and the inline comments.

## A. Review summary

The body of the review. Its footer must contain `Revisión asistida por IA`: follow-ups find the previous review by it.

```markdown
## 🤖 Revisión · <título del PR>

> <🔴|🟠|🟡|🟢> **<Veredicto en una oración: si se puede mergear y, si no, qué falta, dicho en términos de producto.>**

| 🔴 Bloqueantes | 🟠 Importantes | 🟡 Sugerencias | 🎯 Criterios |
|:-:|:-:|:-:|:-:|
| <n> | <n> | <n> | <cumplidos>/<en alcance> |

---

### 🧭 En pocas palabras

<Dos a cuatro líneas sin jerga: qué cambia este PR para el usuario y, si hay hallazgos, qué riesgo trae hoy.>

### 🎯 Criterios de aceptación · <repo>#<n tarea> (historia <repo>#<n historia>)

| | Criterio | Nota |
|:-:|---|---|
| ✅ | <criterio> | |
| ❌ | <criterio> | hallazgo #<k> |
| ❓ | <criterio> | <qué haría falta para verificarlo> |
| ↗ | <criterio> | lo cubre <repo>#<n> |

<If neither the task nor its story has criteria: "La tarea no tiene criterios de aceptación; la revisión se hizo contra <spec / docs / descripción del PR>.">

### 🔍 Hallazgos

| # | | Qué pasa | Dónde |
|:-:|:-:|---|---|
| 1 | 🔴 | <frase funcional, la misma del título del comentario inline> | `<archivo>:<línea>` |
| 2 | 🟠 | <…> | `<archivo>:<línea>` |

El detalle de cada uno está en su comentario en el código.

### 💡 Sugerencias *(only when there are 🟡)*

1. 🟡 **<título>**: <qué mejora y por qué vale la pena, en una línea>. `<archivo>:<línea>`

### 🔗 Impacto en otros repos *(only when the project has several repositories)*

| Cambio de contrato | Quién lo usa | Estado |
|---|---|---|
| <ruta, payload, evento o tipo> | <repo>: <pantalla o módulo> | ✅ documentado / ❌ sin nota (hallazgo #<k>) |

<Or: "El PR no cambia contratos que usen otros repos.">

### 📎 Hallazgos fuera del diff *(only when GitHub rejected an inline comment)*

<Each finding with template B's content, under a `#### <severity> <title>` heading.>

### 🧪 Verificación

| Check | Resultado |
|---|---|
| CI | 🟢 pasa · 🔴 falla: <job y causa> · ⚪ no hay |
| Build, lint y tests locales | 🟢 pasan · 🔴 <qué falla> · ⚪ no se corrieron |
| Funcional (<skill>) | 🟢 coincide · 🔴 <diferencia> · ⚪ no aplica |

---
<sub>🤖 Revisión asistida por IA · commit `<sha corto>`</sub>
```

## B. Inline finding

One per 🔴 or 🟠, on the changed line. Its footer must contain `🤖 Generado por IA`.

````markdown
**<🔴|🟠> <Qué pasa, en una frase funcional>**

#### 🧭 Qué pasa

<Para alguien que no conoce el código: qué ve o sufre el usuario, en qué situación (rol, estado, dato). Un ejemplo concreto: "Un cajero con permiso de supervisor cierra una caja con un retiro en curso: el retiro queda sumado dos veces en el arqueo.">

#### 🔧 Detalle técnico

- **Causa:** <la condición, la consulta o el flujo que falla, con los símbolos involucrados>.
- **Solución:** <el arreglo completo, no el parche mínimo>.

  <Only when the fix fits in the commented lines:>
  ```suggestion
  <código>
  ```
- **Qué más toca el arreglo:** <callers, roles, estados, pantallas o repos que pasan por ese código y cómo quedan; o "nada más">.
- **Tests:** <el test que falla hoy y debería agregarse>.
- **Docs y spec:** <qué actualizar, o "no aplica">.

<sub>📏 <criterio de origen: criterio de aceptación, regla del repo o punto de quality-criteria> · 🤖 Generado por IA</sub>
````

## C. Thread reply

A reply inside the thread of a previous finding. Both the author (moment 2) and the reviewer (moment 3) use it, so a thread reads as one conversation:

```markdown
<✅ **Resuelto**|◐ **Resuelto en parte**|❌ **Sigue pendiente**|💬 **No se cambia**|💬 **Tiene sentido, lo damos por cerrado**> · `<sha corto>`

<Una línea funcional: qué cambió para el usuario, o por qué no se cambia.>
<Una línea técnica, cuando ayuda: qué se tocó y el test que lo cubre, o qué falta.>

<sub>🤖 Generado por IA</sub>
```

- The author uses ✅, ◐ (what's left and why) and 💬 **No se cambia** with the reason (intentional, out of scope with the issue that takes it, already covered by <test>). The reason always comes from the author: never invent one.
- The reviewer uses ✅, ◐, ❌, and 💬 **Tiene sentido, lo damos por cerrado** to accept a convincing reason. It never replies twice with the same ❌.

## D. Author reply comment

A comment on the pull request's conversation (not a review), posted by the author after pushing the fixes. Its footer must contain `Respuesta asistida por IA`: the reviewer's follow-up reads it.

```markdown
## 🔁 Respuesta a la revisión · `<sha corto>`

> <Una oración: qué se corrigió y qué queda abierto.>

| ✅ Resueltos | ◐ En parte | 💬 Sin cambio | ❌ Pendientes |
|:-:|:-:|:-:|:-:|
| <n> | <n> | <n> | <n> |

---

### 📋 Hallazgos

| # | | Hallazgo | Estado | Commit |
|:-:|:-:|---|:-:|---|
| 1 | 🔴 | <título del hallazgo> | ✅ | `<sha corto>` |
| 2 | 🟠 | <…> | 💬 | — |
| 3 | 🟡 | <sugerencia> | ✅ | `<sha corto>` |

### 🧭 Qué cambió

<Dos a cuatro líneas sin jerga: cómo se comporta ahora lo que estaba mal.>

### 🔧 Cambios técnicos

- <cambio, archivo o módulo>
- 🧪 Tests agregados: <tests y qué cubren>

### 💬 Para conversar *(only when something is not changed or partly changed)*

- **#<k> <título>:** <la razón del autor y, si va a otra tarea, su issue>.

---
<sub>🤖 Respuesta asistida por IA</sub>
```

## E. Follow-up summary

The body of the reviewer's follow-up review. Its footer must contain `Revisión asistida por IA`.

```markdown
## 🔁 Seguimiento de la revisión · `<sha anterior>` → `<sha actual>`

> <🔴|🟠|🟡|🟢> **<Veredicto en una oración, en términos de producto.>**

| ✅ Resueltos | ◐ En parte | ❌ Pendientes | 💬 Cerrados | 🆕 Nuevos |
|:-:|:-:|:-:|:-:|:-:|
| <n> | <n> | <n> | <n> | <n> |

---

### 🧭 En pocas palabras

<Dos a cuatro líneas sin jerga: qué quedó resuelto y qué falta para mergear.>

### 📋 Hallazgos anteriores

| # | | Hallazgo | Estado | Nota |
|:-:|:-:|---|:-:|---|
| 1 | 🔴 | <título> | ✅ | `<sha corto>` |
| 2 | 🟠 | <título> | ◐ | <qué falta> |
| 3 | 🟠 | <título> | 💬 | <la razón aceptada, en pocas palabras> |

### 🆕 Hallazgos nuevos *(only when there are)*

| # | | Qué pasa | Dónde |
|:-:|:-:|---|---|
| <k> | 🔴 | <frase funcional> | `<archivo>:<línea>` |

### 🎯 Criterios de aceptación *(only the ones whose status changed)*

| | Criterio | Antes | Nota |
|:-:|---|:-:|---|
| ✅ | <criterio> | ❌ | |

### ⚠️ Se nos pasó en la revisión anterior *(only for a 🔴 on lines that review already saw)*

<El problema, en una línea funcional y su ubicación.>

### 🧪 Verificación

| Check | Resultado |
|---|---|
| CI | 🟢 · 🔴 · ⚪ |
| Build, lint y tests locales | 🟢 · 🔴 · ⚪ |

---
<sub>🤖 Revisión asistida por IA · seguimiento · commit `<sha corto>`</sub>
```
