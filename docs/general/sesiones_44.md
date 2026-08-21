# Sesión 44 — confirmar Fase 2a como causa única de las 6 discrepancias (2026-08-21)

Rama `feature/cu03-reentrenamiento`. Continuación directa de `docs/general/sesiones_43.md`,
que descartó el fix del ancla (`personal_baseline_service.py:45`) como causa de las 6
discrepancias de `run_regression_test.py`, y dejó como sospechoso principal el blend de
`personal_baseline` (Fase 2a) — ya comiteado en `HEAD` (`aed9282 commit fase 2a`), por lo
tanto no exclusivo del working tree sin comitear. Objetivo de esta sesión: confirmar o
descartar Fase 2a de la forma más directa (checkout limpio a `aed9282`), sin corregir nada.
**Nada comiteado.**

## Paso 0 — chequeo de commits intermedios entre baseline y `aed9282`

Antes de tocar el working tree, se pidió explícitamente verificar que no hubiera otro commit
en el medio tocando el ensamblado del score, para saber si comparar contra `aed9282` es una
comparación limpia.

Commit de la corrida baseline citada en `docs/general/correcciones_pre50_aplicadas.md`
(2026-08-13, rama `mejoraDashboard`, 1 solo mismatch conocido): `f5c353f correcciones +
documentacion` (`git log --all --oneline -- docs/general/correcciones_pre50_aplicadas.md`).

`git log --oneline f5c353f..aed9282`:

```
aed9282 commit fase 2a
aded683 fase 1
0f62404 documentacio cu03
8578c78 actualizacion estado caso de uso y cu03
90160dd primeros cambios de cu03
77424b2 actualizacion estado caso de uso y sesion
260d330 primer avance coldstart
6c4ac56 rama cold-start y arranque
4379b80 limpieza .md
69dac7e limpieza
e068605 escenarios
1cf4faf Mejora de casos
bcb05ff Actualizaciones casos para demo50%
```

**No es una comparación de una sola pieza.** De estos, tocan `api/app/scoring/hybrid_service.py`
además de `aed9282`: `6c4ac56`, `260d330` (cold-start, CU-04) y `aded683` (Fase 1). Verificado
con `git show` de cada uno, no solo por nombre de archivo:

- `6c4ac56`/`260d330`: agregan los campos de respuesta `en_aprendizaje`/`total_events`/
  `umbral_aprendizaje` y el softening de `accion_id` en cold-start (`_sin_score_response`,
  bloque final de `process_event`). **No tocan `combine_weighted_average`, decay, ni
  umbrales** — ningún camino hacia el valor numérico de `risk_score_hibrido_dia`.
- `aded683` (Fase 1): adelanta la llamada a `compute_lstm_user_risk` (antes solo se invocaba
  dentro del branch `COBERTURA_COMPLETA`, ahora se llama siempre) y agrega el side-effect
  `update_personal_baseline`. El propio comentario del commit dice "100% aditivo... NO
  participa de `risk_score_hibrido_dia`" — confirmado por lectura: el valor de `lstm_risk`
  que entra a `combine_weighted_average` es el mismo cálculo, solo se adelantó la invocación;
  no hay rama condicional nueva que cambie ese valor.
- `personal_baseline_service.py` no existe antes de `aded683` — solo `aded683` (creación,
  Welford + congelamiento) y `aed9282` (blend) lo tocan.

**Conclusión del chequeo**: ninguno de los commits intermedios introduce lógica condicional
nueva sobre el valor numérico de `risk_score_hibrido_dia` — la única pieza que sí lo hace es
`aed9282` (el blend de Fase 2a). Comparar el working tree completo (Fase 2a + Fase 2b sin
comitear) contra `aed9282` limpio (solo Fase 2a) sigue siendo válido para aislar el aporte de
Fase 2b, con esta salvedad dicha en voz alta en vez de asumida.

## Procedimiento

1. **Estado inicial verificado**: `git status --porcelain` en `feature/cu03-reentrenamiento`,
   `HEAD=aed9282` → mismos 9 `M` + 6 `??` de sesiones 42/43.
2. **Backup**: `git stash push -u -m "sesion44-pre-isolation-backup"`. Working tree queda
   limpio, `HEAD` ya es `aed9282` (no hizo falta `git checkout` adicional).
3. **Regression test**, mismo comando/workaround que sesiones 42/43 (`runpy` in-process, evita
   el problema de env vars vacías en Windows PowerShell):
   ```powershell
   .venv\Scripts\python.exe -c "import os; os.environ['SCORING_API_KEY']=''; os.environ['SCORING_ADMIN_KEY']=''; import runpy; runpy.run_path('scripts/run_regression_test.py', run_name='__main__')"
   ```
4. **Restaurar**: `git stash pop`. `git status --porcelain` verificado idéntico al estado
   inicial (mismos 9 `M` + 6 `??`). Stash consumido automáticamente por el `pop` (no quedó
   entrada en `git stash list`, no hizo falta `git stash drop` aparte).

## Resultado: **idéntico, dígito por dígito — Fase 2a por sí sola reproduce las 6 discrepancias**

```
FALLO: 6 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
 - digital-harlequin-possum-procuratorfiscal 2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
 - digital-harlequin-possum-procuratorfiscal 2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
 - digital-harlequin-possum-procuratorfiscal 2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
 - digital-harlequin-possum-procuratorfiscal 2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
 - digital-harlequin-possum-procuratorfiscal 2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
 - big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=49.269925 diff=17.848694
```

Nota aparte, no bloqueante: mismo error de escritura a Postgres ya documentado en
`sesiones_42.md` (`SUPABASE_DB_URL no configurada`, problema de orden de imports de módulo,
orthogonal a esto, no afecta la comparación de `risk_score_hibrido`).

### Tabla de comparación — sesión 42/43 (working tree completo) vs. sesión 44 (`aed9282` limpio)

| uid | fecha | esperado | actual (42/43, Fase 2a+2b) | actual (44, solo Fase 2a) | diff |
|---|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 2020-05-15 | 97.198663 | 95.104571 | 95.104571 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-19 | 96.917058 | 92.935623 | 92.935623 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-20 | 97.007119 | 92.378101 | 92.378101 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-22 | 96.700776 | 90.826723 | 90.826723 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-09-08 | 98.742049 | 97.725902 | 97.725902 | idéntico |
| big-maroon-lynx-radiocontroller | 2022-09-29 | 31.421232 | 49.269925 | 49.269925 | idéntico |

## Conclusión

**Fase 2a (blend de `personal_baseline`, ya comiteada en `aed9282`) queda confirmada como
causa única de las 6 discrepancias.** Sobre `aed9282` limpio — sin ninguna línea de Fase 2b
(`drift_service.py`, `check_and_rotate_anchor`, el fix del ancla, ni el reordenamiento en
`_mutate` alrededor de `update_personal_baseline`/drift) — el resultado es bit-idéntico al del
working tree completo. Fase 2b no aporta ni un dígito de diferencia: **queda completamente
descartada** como causa, no solo el fix del ancla puntual (ya descartado en `sesiones_43.md`).

Esto también implica, por lectura directa (no inferencia): la regresión está presente desde el
commit `aed9282` en adelante, sin necesidad de tocar ningún archivo del working tree sin
comitear — cualquier rama que parta de `aed9282` (o lo tenga mergeado) hereda las 6
discrepancias.

Con la salvedad del Paso 0: esto aísla Fase 2a *dentro del conjunto de commits entre
`f5c353f` y `aed9282`* frente a Fase 2b. No aísla Fase 2a frente a los commits de cold-start
(`6c4ac56`/`260d330`) ni frente a Fase 1 (`aded683`) de forma tan directa — para eso haría
falta correr el test también en `aded683` (Fase 1 sola, sin blend) y en un commit anterior a
`6c4ac56`/`260d330` (sin cold-start), algo que esta sesión no hizo. Por lectura de código
(Paso 0) ninguno de esos dos participa del ensamblado numérico, así que es la explicación más
probable, pero no está confirmado empíricamente con el mismo rigor que Fase 2a vs. Fase 2b.

### Causa raíz todavía sin investigar

Esta sesión (como las dos anteriores) aísla, no corrige. La causa concreta dentro del blend de
Fase 2a (`hybrid_service.py` — cálculo de `w_personal`, o `personal_risk_percentile`/
`blend_con_personal` en `personal_baseline_service.py`) que produce estos valores queda para
otra sesión. Dato a favor de investigar ahí primero: los 5 casos de
`digital-harlequin-possum-procuratorfiscal` son de cobertura `parcial` con
`total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` — el blend debería estar con `w_personal`
bajo o nulo ahí (`w_personal = min(total_events / N_MIN, 1.0) * W_PERSONAL_MAX`), y sin embargo
el script exige match exacto justo en esos casos.

## Estado final

- Working tree restaurado exactamente al estado previo a esta sesión (`git status --porcelain`
  verificado idéntico, mismos 9 `M` + 6 `??`).
- Stash de backup (`sesion44-pre-isolation-backup`) creado y consumido por `git stash pop`,
  sin entradas residuales en `git stash list`.
- **Nada comiteado en ningún paso.**
- Las 6 discrepancias siguen sin resolverse — este documento confirma la causa (Fase 2a) y
  descarta Fase 2b, no cierra el tema.

## Archivos modificados esta sesión

- `docs/general/sesiones_44.md` (nuevo, este archivo).

Ningún archivo de `api/app/scoring/` quedó con cambios netos — el checkout temporal a
`aed9282` (vía stash) se deshizo en el paso 4 y el diff final coincide con el de inicio de
sesión.
