# Desactivado

`deliver` y el merge gate de `pr-review` están desactivados porque no se usan. Se guardan acá para no perder el trabajo: lo que está fuera de `skills/` no se carga como skill.

- `deliver/`: la skill y su script del Workflow tool. Diseño en `docs/deliver-design.md`.
- `merge-gate.md`: condiciones del veredicto (✅ listo, 👀 revisión humana, ❌ cambios), evidencia y sign-off.
- `scripts/merge_gate.py` sigue en `scripts/` porque `complexity.py` usa sus funciones de rutas sensibles; sus comandos `check`, `show` y `publish` eran del gate.
- Los modos `--auto` de `task` y `review` quedaron: los usa `deliver`.

Para reactivarlo: volver a mover `deliver/` a `skills/` y `merge-gate.md` a `references/`, y restaurar desde el commit `e37276b` el `pr-review/SKILL.md` con el gate, las líneas de `deliver` en `rules/core.md` y el README.
