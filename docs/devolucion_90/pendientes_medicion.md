# Pendientes de medición con el default del 16/11: protocolo y resultados

Responde a `pendientes_medicion_codigo.md` (raíz del repo). El default vigente es el IF sin país, más la regla de ubicación en `critico`, más la novedad informativa (`t4_modelo.md`).

## Protocolo (escrito y commiteado antes de medir)

Reglas:
- Solo datos reales (CLUE-LDS). **No se toca HOLDOUT.**
- No se cambia código de producción; los scripts de medición van en `data/sandbox/20261116/pend/` o en `scripts/evidencia/`.
- Se calcula el SHA-256 de `models/score_hibrido/*`, `scripts/models/*` y `data/feature/*.pkl` antes (`data/sandbox/20261116/pend/hash_antes.txt`) y después. Si cambia, la medición se invalida.
- **Control antes de cada cifra nueva:** cuando hay un script previo, primero se lo corre con los artefactos anteriores (`data/sandbox/20261116/respaldo_vigente/`, en una copia en sandbox) y tiene que reproducir la cifra vieja (±0,05 puntos). Si no la reproduce, esa cifra se frena y se informa, sin dar la nueva.
- No se itera. Se hace una corrida por cifra; si falla por una causa técnica (y no por el resultado), se repite y se registra.
- El resultado se publica sea cual sea. Ninguna cifra decide un cambio de default en este trabajo.

Criterio y método por ítem:

| # | Método | Control | Qué se reporta |
|---|---|---|---|
| 1 | `data/sandbox/20261031/g8/replay_g8.py` adaptado al default (sin el cuantil de `g7`: la novedad es informativa). Son los mismos 51 usuarios, post-corte desde el 2021-08-03 | Los artefactos anteriores con novedad al nivel deben dar 2,66 / 1,29 | % de días con algún evento ≥ alto y % de días que cierran en alto. La fecha de origen es el 31/10, no el 15/11 |
| 2 | `data/sandbox/20261030/frio/medir_frio.py`, columna A (ISO crudo), sobre los 130 usuarios de frío genuino (sin HOLDOUT) | Los artefactos anteriores deben dar 11,43 % | FPR ≥ alto en los primeros 3 días, con IC |
| 3 | `scripts/evidencia/metricas_sin_etiquetas.py` sobre `isoforest_test_results.parquet` vigente | Ninguno (lo regeneró T4c) | Tasa de anomalías del IF en test (n de 12.236) |
| 4 | Lo mismo que dio 15,17 % (R1 de `48_`), es decir ISO sin calibrar como único detector en DEV | Los artefactos anteriores deben dar 15,17 % | FPR ≥ alto |
| 5 | Lectura de `scripts/evidencia/bench_rnf01_resultado_iso_20261116.json` | — | Máximo y eventos/s |
| 6 | `bench_rnf01` con 2 semillas más (43, 44), los mismos n, warmup y uids | — | p95 y máximo por semilla |
| 7 | `scripts/demo_exfil.py` local, en dos variantes: sin VPN y `--vpn RU`. **Criterio previo:** sin VPN se espera que no pase de medio (~57, `demo/ensayos.md`); con VPN, el crítico tiene que venir de la regla de ubicación | — | Evento y score en que llega a alto y a crítico, motivo y acción |
| 8–10 | EC2 con la release `20261116-103416-4e85d1d`: `demo/reset_toma.ps1`, agente real, suite en la instancia y rearranque. **La instancia se apaga con `apagar.ps1` siempre** | — | Tiempo a crítico, acción y reversión; resultado de la suite; segundos hasta listo |
| 11 | `scripts/cobertura_local.ps1` más `coverage combine` de API y agente | — | Líneas + ramas del total |
| 12 | Clon limpio del HEAD en sandbox, con los flags de `.github/workflows/ci.yml` | — | Aprobadas, omitidas y cobertura |
| 13 | `pytest --collect-only` y filtro por la fixture `camino_v1` | — | Funciones y casos |
| 14 | Lectura de `frontend/src/components/badges.test.tsx` | — | Sí o no, y qué cubre |
| 15 | Etiquetado provisional de las 8 alertas que el modelo sin país agrega (T4c), con el protocolo de `docs/etiquetado/`, en un archivo aparte, sin tocar las etiquetas congeladas | — | (14 + k) / 111 con IC bootstrap por usuario, rotulado "provisional, pendiente de analista" |

## Resultados

(se completa después de medir: una tabla por #, con el valor, la fecha, el commit y el script o la salida)
