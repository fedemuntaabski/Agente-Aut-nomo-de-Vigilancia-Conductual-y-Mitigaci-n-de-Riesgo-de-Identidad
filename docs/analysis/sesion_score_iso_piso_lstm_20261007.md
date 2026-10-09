# Prueba confirmatoria: score ISO con piso LSTM y decay asimétrico (2026-10-07)

**Rama:** `feature/score-iso-piso-lstm`, creada desde `experiment/candidatos-score` después de commitear la sesión anterior (`0a9b3ef feat(benchmark): candidatos de score sin reentrenar`, sin trailers; quedaron fuera `.claude/settings.json`, `docs/general/*.md` y `scripts/analysis/gap_5a_*`). Esta sesión no tiene commits.
**Punto de partida:** `benchmark_deteccion_baseline_20261006.md` y `candidatos_score_20261007.md`.
**Alcance:** solo la Parte 1 (offline). **K no pasó el gate, así que no se implementó nada**: no se tocaron `api/`, `agent/`, notebooks, artefactos ni salidas offline, y no hizo falta el snapshot en `scripts/models_snapshot_20261007/`. Todo corrió con `SUPABASE_DB_URL=` vacío y FakeRedis. No se escribió en Redis ni en Postgres reales.
**Cómputo:** `candidatos.py --confirmar` 34 s (1.000 remuestreos) y `control_demo.py --candidato` ~1 min.

## Veredicto

**K = `A0B3C2D0` NO pasa el gate.** Falla 2 de los 5 puntos estadísticos en VAL, y el punto 6 de la demo:
- **Punto 2 (VAL):** recall medio en ≥alto en los primarios sin país 0,127 contra 0,178 de V (−0,051; margen −0,02).
- **Punto 3 (VAL):** AUC de S1_similar 0,402 contra 0,459 (−0,056; margen −0,03).
- **Punto 6b:** demo_exfil B **nunca llega a alto** (score 76-80, umbral de alto de K 95,2).

En TEST, K cumple los puntos 1-4, y los puntos 1, 4 y 5 los cumple en los dos subconjuntos. Siguiendo la consigna, no se probaron otros candidatos ni se ajustaron parámetros después de ver los resultados.

**Recomendación (la misma de la sesión anterior):** mantener el cálculo vigente y aplicar los umbrales calibrados con el comando de la sección 4.

---

## 1. Protocolo

- **Candidatos:** V = `A0B0C1D0` (vigente) y K = `A0B3C2D0`. En K, el LSTM se agrega con la media acumulada, el score es el risk ISO, el LSTM solo actúa como piso (`anom_lstm` = risk > 95 → alto), se mantiene el piso por `is_anomaly_iso`, el decay es `s_t = max(crudo_t, s_{t-1}·0,5^(Δd/3))` y el país no cambia.
- **Umbrales:** `candidatos.calibrar()` sobre los 49.016 usuario-días limpios pre-corte (`date < 2021-08-03`) de los 909 uids. Objetivo de tasa de nivel, con el piso incluido: medio 20%, alto 5% y crítico 1%.
  - V: medio 50,14 · alto 71,87 · crítico 81,80 (los mismos de la sesión anterior).
  - K: medio 80,79 · alto 95,23 · crítico 99,00.
- **Insumos:** las salidas de `puntuar.py` (tag `vigente`) de la sesión anterior, sin volver a correrlo.
- **IC 95%:** bootstrap con 1.000 remuestreos (seed 42), remuestreando víctimas de forma **conjunta**: el mismo remuestreo se usa para todos los escenarios y para los dos candidatos. Por eso la diferencia K − V tiene un IC pareado. VAL (13 víctimas) y TEST (14) se reportan por separado. Para la FPR de población, el bootstrap es sobre usuarios.
- **Regla de decisión, fijada antes de correr:** K pasa un punto si su estimación puntual es ≥ la de V menos el margen. Los IC son informativos.
- **Interpretación del punto 4:** el recall en ≥alto con país es la media de S2_k2, S2_k5 y S2_k10 con país.
- **Chequeo de consistencia:** los números de V reproducen los de la sesión anterior. VAL: AUC 0,678 y recall 0,178. TEST: 0,845 y 0,180. S1: 0,46/0,55 en VAL y 0,62/0,66 en TEST.

## 2. Tabla del gate

Celda = estimación [IC 95%].

| # | sub | métrica | V | K | K − V | margen | pasa |
|---|---|---|---|---|---|---|---|
| 1 | VAL | AUC media primarios sin país | 0,678 [0,593–0,810] | 0,857 [0,793–0,929] | +0,178 [+0,070–+0,271] | ≥ −0,02 | ✔ |
| 2 | VAL | recall ≥alto medio primarios sin país | 0,178 [0,058–0,355] | 0,127 [0,026–0,297] | **−0,051** [−0,228–+0,056] | ≥ −0,02 | **✘** |
| 3 | VAL | AUC S1_similar sin país | 0,459 [0,333–0,589] | 0,402 [0,284–0,535] | **−0,056** [−0,136–+0,020] | ≥ −0,03 | **✘** |
| 3 | VAL | AUC S1_disimil sin país | 0,550 [0,410–0,672] | 0,548 [0,395–0,697] | −0,002 [−0,102–+0,092] | ≥ −0,03 | ✔ |
| 4 | VAL | recall ≥alto S2 con país | 0,957 [0,927–0,981] | 1,000 [1,000–1,000] | +0,043 [+0,019–+0,073] | ≥ −0,05 | ✔ |
| 1 | TEST | AUC media primarios sin país | 0,845 [0,790–0,902] | 0,922 [0,906–0,939] | +0,077 [+0,022–+0,135] | ≥ −0,02 | ✔ |
| 2 | TEST | recall ≥alto medio primarios sin país | 0,180 [0,077–0,318] | 0,162 [0,042–0,306] | −0,018 [−0,169–+0,090] | ≥ −0,02 | ✔ (por 0,002) |
| 3 | TEST | AUC S1_similar sin país | 0,621 [0,536–0,707] | 0,602 [0,506–0,694] | −0,020 [−0,083–+0,036] | ≥ −0,03 | ✔ |
| 3 | TEST | AUC S1_disimil sin país | 0,655 [0,544–0,755] | 0,677 [0,585–0,763] | +0,022 [−0,049–+0,109] | ≥ −0,03 | ✔ |
| 4 | TEST | recall ≥alto S2 con país | 0,954 [0,928–0,978] | 1,000 [1,000–1,000] | +0,046 [+0,022–+0,072] | ≥ −0,05 | ✔ |

| # | población de test (12.268 usuario-días) | V | K | máximo para K | pasa |
|---|---|---|---|---|---|
| 5 | FPR ≥alto | 0,044 [0,021–0,075] | 0,015 [0,007–0,027] | 0,06 | ✔ |
| 5 | FPR crítico | 0,013 [0,003–0,031] | 0,005 [0,002–0,010] | 0,015 | ✔ |

| # | control de la demo (`control_demo.py --candidato --json confirmatoria.json`) | V calibrado | K | pasa K |
|---|---|---|---|---|
| 6a | caso_bajo_riesgo queda debajo de alto | ✔ (máx. medio) | ✔ (siempre bajo: máx. 67,5 < 80,8) | ✔ |
| 6b | demo_exfil B llega a alto y no baja al cerrar el chunk 1 | ✘ (alto → bajo en el ciclo 8) | ✘: **nunca llega a alto**. Ya no baja al cerrar el chunk (76,6 → 76,6), pero queda en bajo todo el tiempo | **✘** |
| 6c | demo_exfil A llega a crítico | ✔ (ciclo 7) | ✔ (desde el ciclo 11, score 99,4 ≥ 99,0) | ✔ |

## 3. Lectura

1. **K ordena mejor pero alerta menos.** Ganar en AUC en VAL y en TEST (+0,18 y +0,08) confirma la señal post-hoc de la sesión anterior: con el LSTM fuera del promedio y sin suavizar las subidas, ISO domina el ranking. Pero el gate mide la alerta operativa, y ahí K pierde en VAL. Calibrado al 5% sobre train, el umbral de alto de K queda en 95,2, y solo pasan los días extremos de ISO.
2. **Con K, la calibración no se sostiene fuera de muestra, y esta vez hacia abajo.** La FPR de ≥alto en test es 1,5% contra el 5% de train. El decay asimétrico (`max` con el día previo decaído) infla la cola del score en train, porque los usuarios con historia larga arrastran picos. Eso sube el umbral, y en test la cola es más fina. Parte del recall que pierde K se explica por eso. Recalibrar para recuperarlo sería ajustar después de ver el resultado, así que no se hizo.
3. **Demo:** K resuelve el salto al cerrar el primer chunk (el score queda en 76,6-76,9 en vez de caer a 48,8), pero con umbrales calibrados la escena de exfiltración sin VPN no llega a alto. El agregado parcial de ISO (~76) más el blend personal (~77) quedan lejos de 95,2. Con VPN, K llega a crítico más tarde que V (ciclo 11 en vez de 7), porque en el ciclo 7 el score de K es 90,5, que está por debajo de 99,0.
4. **S1_similar en VAL:** el LSTM promediado aportaba algo de señal en los swaps entre usuarios parecidos (la única categoría donde el híbrido no diluía a ISO, según el baseline). Al sacarlo del promedio, esa señal se pierde. En TEST la diferencia queda dentro del margen.

## 4. Comando para aplicar el vigente calibrado (lo corre el autor)

`config_store.get_umbrales()` lee `scoring:config:umbrales` de Redis y, si no hay valor, cae al json. El PUT reemplaza cualquier override que exista, así que conviene mirar antes qué hay. Es el mismo conjunto de niveles, así que no hace falta mandar `acciones` ni `notif_niveles`. Queda auditado en `historial_politicas`. La API local escucha en `127.0.0.1:8001` (`agent/config.py:DEFAULT_API_URL`); si se corre en otro puerto, hay que ajustarlo.

```bash
# 1. ver el override actual (si no hay, devuelve los 40/70/90 del json)
curl -s http://127.0.0.1:8001/config/umbrales -H "X-API-Key: $SCORING_ADMIN_KEY"

# 2. aplicar el vigente calibrado (cuantiles 20/5/1% sobre usuario-dias pre-corte)
curl -s -X PUT http://127.0.0.1:8001/config/umbrales \
  -H "X-API-Key: $SCORING_ADMIN_KEY" -H "Content-Type: application/json" \
  -d '{"bajo": [0.0, 50.136], "medio": [50.136, 71.8686], "alto": [71.8686, 81.7965], "critico": [81.7965, 100.0001]}'
```

Valores sin redondear (de `data/benchmark/candidatos/confirmatoria.json`): medio 50,13598, alto 71,86857 y crítico 81,79641. Los valores redondeados a 4 decimales quedan por encima de los exactos, así que la tasa de nivel no sube. El techo 100.0001 es el mismo de `config_score_hibrido.json`.

Efecto esperado, medido en la sesión anterior: FPR de ≥alto en test 4,4% y de crítico 1,3%. El recall en ≥alto queda parecido al de 40/70/90 (VAL 0,18 contra 0,21, TEST 0,18 contra 0,19) y medio pasa del 60% al 32% de los días limpios. En la demo, la escena normal queda con un margen de 3,4 puntos hasta alto, y la exfil B baja de alto a **bajo** al cerrar el primer chunk (hoy baja a medio). Esa discontinuidad sigue sin resolverse.

## 5. Riesgos y limitaciones

- **Pocas víctimas:** 13 en VAL y 14 en TEST. Casi todos los IC de las diferencias de recall cruzan el 0. Sobre todo el punto 2: K − V en VAL = −0,051 [−0,228; +0,056]. El gate decide por estimación puntual, como estaba fijado. Un rechazo con un IC tan ancho no prueba que K sea peor: dice que no hay evidencia de que no lo sea dentro del margen pedido.
- **Las mismas víctimas de VAL ya se usaron para proponer K** (post-hoc de la sesión anterior), así que la prueba en VAL no es independiente. TEST sí lo es, y ahí K pasa los puntos 1-4. Lo que no pasa en ningún subconjunto es la demo (6b).
- La FPR de K en test (1,5%) muestra que su calibración depende mucho de la historia larga de cada usuario (efecto del decay asimétrico). Cualquier candidato futuro con C2 debería calibrarse con eso en cuenta.
- El blend personal (Fase 2a) entra en la demo y no en el benchmark, igual que en las sesiones anteriores.

## 6. Archivos tocados y git status

**Commit previo:** `0a9b3ef feat(benchmark): candidatos de score sin reentrenar`, en `experiment/candidatos-score`, sin trailers. Incluye `scripts/benchmark/{README.md,control_demo.py,puntuar.py,candidatos.py}` y `docs/analysis/candidatos_score_20261007.md`.

**En `feature/score-iso-piso-lstm` (sin commitear):**
- `scripts/benchmark/candidatos.py`: modo `--confirmar <candidato>` (`confirmar`, `gate_bootstrap` con remuestreo conjunto y diferencia pareada, `fpr_poblacion_test`, márgenes del gate). El flujo por pasos no cambia.
- `scripts/benchmark/control_demo.py`: `--json <ruta>` para `--candidato` (default `ganador.json`, así lo anterior se reproduce igual). La etiqueta pasa de "ganador" a "candidato".
- Nuevo: este documento.

**Salidas (gitignoradas), en `data/benchmark/candidatos/`:** `confirmatoria.{md,json}`, `confirmatoria_gate.csv` y `control_demo_confirmatoria.txt`. `componentes()` volvió a escribir las referencias A1/A2 (`lstm_a{1,2}_*_vigente.pkl`); son deterministas, con el mismo contenido.

**Reproducir:**
```bash
SUPABASE_DB_URL= SCORING_FAKE_REDIS=1 python scripts/benchmark/candidatos.py --confirmar A0B3C2D0
SUPABASE_DB_URL= SCORING_FAKE_REDIS=1 IAM_PROVIDER=none python scripts/benchmark/control_demo.py --candidato --json data/benchmark/candidatos/confirmatoria.json
```

**`git status --short`** al cierre:
```
 M .claude/settings.json
 M scripts/benchmark/candidatos.py
 M scripts/benchmark/control_demo.py
?? docs/analysis/sesion_score_iso_piso_lstm_20261007.md
?? docs/general/diagnostico_alternativas_agregacion_rms_20260902.md
?? docs/general/gap_5a_full_run_comandos_20260904.md
?? docs/general/rf21_promocion_real_intento2_20260902.md
?? scripts/analysis/gap_5a_checkpoint/
?? scripts/analysis/gap_5a_full_run.pid
```
`.claude/settings.json`, `docs/general/*` y `scripts/analysis/gap_5a_*` venían de antes y no se tocaron.
