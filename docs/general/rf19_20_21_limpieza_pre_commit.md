# Limpieza pre-commit RF-19/20/21 — 2026-08-23

Solo lectura. Nada borrado ni comiteado. Decisión de qué purgar queda en el autor.

## 0. Git status

`git status --porcelain` vacío. RF-19/20/21 ya comiteados (`19b01da rf19` → `8a7b47f quinto propmt`). No hay nada pendiente de `git add`; el punto de decisión es si los commits + datos de prueba en Redis/Postgres quedan como están.

## 1. Redis — uids `smoketest-*`

| uid | eventos en lista |
|---|---|
| `smoketest-coldstart-1787253128` | 24 |
| `smoketest-rf19-1787420653` | 1 |
| `smoketest-rf19-broken-1787420653` | 1 |
| `smoketest-sensible-1787253232` | 3 |

Otros uids no-smoketest presentes (demo/legítimos, no tocados): `catalogo-acciones-demo`, `demo-conexion-red`, `demo-pfi`, `drift-fase2b-test`, `drift-fase2b-test-broken`, `usuario-normal-demo`.

**Anomalía encontrada (no pedida, marcada igual)**: SCAN devolvió también keys `scoring:config:acciones`, `scoring:config:email_admin`, `scoring:config:emails_admin`, `scoring:config:eventos_recientes`, `scoring:config:notif_niveles`, `scoring:config:reentrenamiento`, `scoring:config:umbrales` — prefijo doble `scoring:config:`, distinto del prefijo real `config:*` que usa `config_store.py`. Parecen huérfanas/duplicadas, no uids reales. Origen no investigado — fuera del pedido original, pero vale mirarlo aparte.

## 2. Postgres

### `historial_reentrenamientos` — filas `actor LIKE 'validacion-rf%'`

| id | actor | fecha | variacion_metrica (resumen) |
|---|---|---|---|
| 4 | validacion-rf20 | 2026-08-22 | fila de marca, no reentrenamiento real |
| 5 | validacion-rf20 | 2026-08-22 | fila de marca, no reentrenamiento real |
| 9 | validacion-rf21-real | 2026-08-22 19:51 | iso/lstm promovidos |
| 10 | validacion-rf21-simulado | 2026-08-22 19:51 | iso rechazado (empeora) |
| 11 | validacion-rf21-fix-regresion | 2026-08-22 20:43 | iso/lstm promovidos |
| 12 | validacion-rf21-fix-camino1 | 2026-08-22 20:43 | iso/lstm promovidos |
| 13 | validacion-rf21-fix-camino2 | 2026-08-22 20:43 | iso rechazado (empeora) |

7 filas de validación. Única fila no-validación en la tabla: `actor='scheduler-automatico'` (1 fila, real).

### `metricas_modelo` — sin columna `actor`/`uid`, se listan todas

12 filas, ids 7-18, todas `2026-08-22` entre 19:51 y 20:43 — mismo rango horario que las filas `validacion-rf21-*` de arriba, correlacionan 1:1 por timestamp:

| id | modelo | metrica_valor | es_vigente | created_at | correlación probable |
|---|---|---|---|---|---|
| 7 | iso | 0.007928 | False | 19:51:13 | baseline previo, ya reemplazado |
| 8 | lstm | 0.115535 | False | 19:51:13 | baseline previo, ya reemplazado |
| 9 | iso | 0.007928 | False | 19:51:15 | validacion-rf21-real |
| 10 | lstm | 0.115535 | False | 19:51:15 | validacion-rf21-real |
| 11 | iso | 0.507928 | False | 19:51:17 | validacion-rf21-simulado (fabricado, rechazo) |
| 12 | lstm | 0.115535 | False | 19:51:17 | validacion-rf21-simulado |
| 13 | iso | 0.007928 | False | 20:43:33 | validacion-rf21-fix-regresion |
| 14 | lstm | 0.115535 | False | 20:43:33 | validacion-rf21-fix-regresion |
| 15 | iso | 0.007928 | **True** | 20:43:34 | validacion-rf21-fix-camino1 — **vigente actual** |
| 16 | lstm | 0.115535 | **True** | 20:43:35 | validacion-rf21-fix-camino1 — **vigente actual** |
| 17 | iso | 0.507928 | False | 20:43:36 | validacion-rf21-fix-camino2 (fabricado, rechazo) |
| 18 | lstm | 0.115535 | False | 20:43:36 | validacion-rf21-fix-camino2 |

Ojo: no hay filas id 1-6 — la secuencia arranca en 7, sin rastro de bootstrap con id bajo.

### `eventos_crudos`

1 fila, uid `smoketest-rf19-1787420653` (2026-08-22 14:50). Los otros 3 uids smoketest no tienen filas acá (capturados antes de que existiera `eventos_crudos`, o no pasaron por `POST /eventos`).

### `drift_alerts` / `historial_scores`

0 filas `smoketest-*` en ninguna de las dos.

## 3. `.gitignore` — confirmado en vivo (`git check-ignore -v`)

```
.gitignore:56:data/**/*.json      → data/clue.json, data/clue_combinado.json
.gitignore:63:scripts/models/**   → los 5 .parquet/.joblib/.keras/.pkl actuales
```

Cobertura confirmada para los 8 paths chequeados, incluido `data/clue.json` (14.86 GB, la duda que había quedado abierta). `data/clue_combinado.json` no existe en el checkout actual — si se regenera, ya queda cubierto por el mismo patrón. Nada suelto sin ignorar.

## Candidatos a limpiar (decisión pendiente del autor)

- 4 uids Redis: `smoketest-coldstart-1787253128`, `smoketest-rf19-1787420653`, `smoketest-rf19-broken-1787420653`, `smoketest-sensible-1787253232`
- 7 filas `historial_reentrenamientos` (ids 4, 5, 9, 10, 11, 12, 13)
- Probablemente 10 filas no-vigentes de `metricas_modelo` (todas menos ids 15/16, que son las vigentes reales)
- 1 fila `eventos_crudos` (uid `smoketest-rf19-1787420653`)

Nada de esto se borró. Confirmar cuáles antes de armar los DELETE/comandos.
