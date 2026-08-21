# Sesión 43 — aislar causa de las 6 discrepancias del regression test (2026-08-21)

Rama `feature/cu03-reentrenamiento`. Continuación de `docs/general/sesiones_42.md`, que
encontró 6 discrepancias reales en `run_regression_test.py` (5 nuevas en
`digital-harlequin-possum-procuratorfiscal`, 1 con salto de magnitud en
`big-maroon-lynx-radiocontroller`) sin aislar la causa. Objetivo de esta sesión: aislar si el
fix del ancla (`personal_baseline_service.py:45`, `sesiones_41.md`) es la causa, **sin
corregir nada**. **Nada comiteado** (pedido explícito, sigue en pie).

## Ajuste sobre el pedido original

Se pidió correr el test en "el commit inmediatamente anterior al fix (antes de la sesión
41)". Verificado con `git log --oneline -8` / `git status --porcelain`: `HEAD` es
`aed9282 commit fase 2a`, y **toda** Fase 2b (`drift_service.py`, los cambios en
`hybrid_service.py`/`redis_state.py`/`history_store.py`/`routes.py`/`schemas.py`) **más** el
fix del ancla están en el mismo working tree sin comitear, mezclados en el mismo diff de
`personal_baseline_service.py`. No existe un commit que aísle "Fase 2b sin el fix" — volver a
`aed9282` habría probado una configuración distinta (sin Fase 2b en absoluto), no lo que se
quería aislar.

En su lugar se revirtió manualmente y de forma quirúrgica **solo** el hunk del fix dentro de
`personal_baseline_service.py`, dejando el resto del working tree (Fase 2a comiteada + Fase
2b completa sin comitear) intacto — el plan B que el propio pedido original ya proponía
(punto 3: "aislarlo mirando exactamente qué cambia... antes/después de ese fix").

## Procedimiento

1. **Backup**: `git stash push -u -m "sesion43-pre-isolation-backup"` seguido de inmediato de
   `git stash apply` — restaura el working tree exacto, la entrada queda en `git stash list`
   como red de seguridad. `git status --porcelain` confirmado idéntico antes/después (mismos
   9 `M` + 6 `??`).
2. **Revertido quirúrgico** (`api/app/scoring/personal_baseline_service.py:45-48`), de:
   ```python
   return PersonalBaselineState(
       iso=new_iso, lstm=new_lstm,
       anchor_iso=state.anchor_iso, anchor_lstm=state.anchor_lstm, anchor_date=state.anchor_date,
   )
   ```
   a la versión pre-fix (documentada en `sesiones_41.md` — los 3 campos `anchor_*` caen a los
   defaults del dataclass al no reenviarse):
   ```python
   return PersonalBaselineState(iso=new_iso, lstm=new_lstm)
   ```
3. **Regression test**, mismo comando/workaround que `sesiones_42.md` (`runpy` in-process para
   evitar el problema de env vars vacías en Windows PowerShell):
   ```powershell
   .venv\Scripts\python.exe -c "import os; os.environ['SCORING_API_KEY']=''; os.environ['SCORING_ADMIN_KEY']=''; import runpy; runpy.run_path('scripts/run_regression_test.py', run_name='__main__')"
   ```

## Resultado: **idéntico, dígito por dígito — el fix del ancla NO es la causa**

```
FALLO: 6 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
 - digital-harlequin-possum-procuratorfiscal 2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
 - digital-harlequin-possum-procuratorfiscal 2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
 - digital-harlequin-possum-procuratorfiscal 2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
 - digital-harlequin-possum-procuratorfiscal 2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
 - digital-harlequin-possum-procuratorfiscal 2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
 - big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=49.269925 diff=17.848694
```

Exit code: 1. Comparación uid por uid, fecha por fecha, contra `sesiones_42.md`: **mismos 6
casos, mismos valores `actual` hasta el último decimal impreso**. Sin el fix del ancla, el
resultado no cambia en absoluto.

### Tabla de comparación

| uid | fecha | esperado | actual (sesión 42, con fix) | actual (sesión 43, sin fix) | diff |
|---|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 2020-05-15 | 97.198663 | 95.104571 | 95.104571 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-19 | 96.917058 | 92.935623 | 92.935623 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-20 | 97.007119 | 92.378101 | 92.378101 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-22 | 96.700776 | 90.826723 | 90.826723 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-09-08 | 98.742049 | 97.725902 | 97.725902 | idéntico |
| big-maroon-lynx-radiocontroller | 2022-09-29 | 31.421232 | 49.269925 | 49.269925 | idéntico |

## Conclusión

**El fix de `personal_baseline_service.py:45` (preservar `anchor_iso`/`anchor_lstm`/
`anchor_date` al reconstruir `PersonalBaselineState`) descarta como causa de las 6
discrepancias.** Es exactamente el resultado esperado por lectura de código: esos 3 campos
solo alimentan `drift_service.check_and_rotate_anchor()` (detección/auditoría de drift, ver
`CLAUDE.md`), que nunca participa del ensamblado de `risk_score_hibrido_dia` — el fix no tiene
ningún camino posible hacia el score que compara `run_regression_test.py`. La confirmación
empírica (salida bit-idéntica con y sin el fix) cierra el caso sin ambigüedad.

### Sospechoso principal que queda para investigar después

Con el fix del ancla descartado, quedan dos candidatos dentro de lo que sigue sin aislar
(no se tocó ninguno de los dos en esta sesión):

1. **Blend de `personal_baseline` (Fase 2a)** — ya está comiteado en `HEAD` (`aed9282 commit
   fase 2a`), así que **ni siquiera es exclusivo del working tree sin comitear**: si el blend
   en sí introdujo las 5 discrepancias nuevas de `digital-harlequin-possum-procuratorfiscal`
   (cobertura parcial, `total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`, blend
   supuestamente inactivo ahí), podría estar presente desde antes de esta rama incluso —
   candidato de mayor prioridad a revisar, porque el criterio de éxito del script exige match
   exacto ahí precisamente cuando el blend no debería aportar nada.
2. **Resto de la implementación de Fase 2b** (todo lo no revertido en este experimento:
   `check_and_rotate_anchor` en sí, o el orden de llamadas nuevo dentro de
   `hybrid_service._mutate` alrededor de `update_personal_baseline`/drift) — menos probable
   por diseño (Fase 2b es detección/auditoría pura, documentada como no participante del
   ensamblado del score), pero no descartado empíricamente todavía.

Sugerencia para la próxima sesión de aislamiento (no ejecutada acá): revertir temporalmente
el llamado a `check_and_rotate_anchor()` en `hybrid_service._mutate` (mismo patrón quirúrgico
de esta sesión) para terminar de descartar o confirmar el candidato 2; si el resultado sigue
siendo idéntico, el candidato 1 (blend Fase 2a, ya comiteado) queda como el más probable, y
ahí el `git checkout` a un commit anterior a `aed9282` sí sería una comparación limpia y
válida (a diferencia de esta sesión).

## Estado final

- Working tree restaurado exactamente al estado previo a esta sesión (`git status --porcelain`
  y `git diff --stat` verificados, mismos 9 `M` + 6 `??`, `personal_baseline_service.py` con
  el fix aplicado de nuevo).
- Stash de backup (`sesion43-pre-isolation-backup`) creado, verificado innecesario tras
  confirmar la restauración exacta, y borrado (`git stash drop`).
- **Nada comiteado en ningún paso.**
- Las 6 discrepancias siguen sin resolverse — este documento solo descarta una causa
  candidata, no cierra el tema.

## Archivos modificados esta sesión

- `docs/general/sesiones_43.md` (nuevo, este archivo).

Ningún archivo de `api/app/scoring/` quedó con cambios netos — el revertido temporal del
paso 2 se deshizo en el paso 5 y el diff final coincide con el de inicio de sesión.
