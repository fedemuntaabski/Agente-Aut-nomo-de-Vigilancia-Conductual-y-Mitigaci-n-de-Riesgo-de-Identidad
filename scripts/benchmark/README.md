# Benchmark de detección

Escenarios con etiqueta conocida sobre CLUE-LDS para medir IsoForest, LSTM AE e híbrido.
Diseño y resultados: `docs/analysis/benchmark_deteccion_baseline_20261006.md`.
Solo lectura: no reentrena, no toca artefactos, Redis ni Postgres. Salidas en `data/benchmark/<run>/` (gitignorado).

Desde la raíz del repo, con el `.venv`:

```
python scripts/benchmark/generar_escenarios.py --run base --seed 42   # ~20 s: mundos.parquet, escenarios.parquet, manifest.json
python scripts/benchmark/puntuar.py --run base --tag vigente           # ~2,5 min: scores_vigente.parquet, secuencias_vigente.parquet
python scripts/benchmark/metricas.py --run base --tag vigente          # ~6 min: metricas_vigente.{csv,md}, carga_alertas_vigente.csv
python scripts/benchmark/control_demo.py                               # ~30 s: caso_bajo_riesgo vs demo_exfil (FakeRedis)
```

Modelo candidato: `puntuar.py --artifacts-dir RAIZ --tag candidato`, donde `RAIZ` replica el layout del repo
(`scripts/models/`, `data/feature/`, `models/score_hibrido/`). Después `metricas.py --tag candidato`.
`puntuar.py` imprime chequeos de paridad contra las salidas offline del mismo set (Fase5/Fase6), si existen.
Misma seed ⇒ mismos sha256 en `manifest.json`.

Candidatos de score sin reentrenar (`docs/analysis/candidatos_score_20261007.md`):

```
python scripts/benchmark/puntuar.py --run base --tag vigente                       # + dias_/chunks_vigente.parquet
python scripts/benchmark/puntuar.py --run base --tag neutral --neutralizar-pais    # ubicacion fuera de los modelos (D1)
python scripts/benchmark/candidatos.py                                             # ~3,5 min: seleccion por pasos -> data/benchmark/candidatos/
python scripts/benchmark/control_demo.py --candidato                               # demo: vigente vs ganador.json
```

Benchmark ampliado DEV/HOLDOUT (`docs/analysis/modelos_v2_20261008.md`) y cierre (`docs/analysis/sesion_cierre_modelos_20261008.md`):

```
python scripts/benchmark/generar_escenarios.py --run ampliado --seed 42                      # mundos DEV 63 / HOLDOUT 60 victimas
python scripts/benchmark/puntuar.py --run ampliado --tag v1                                  # solo DEV (HOLDOUT bloqueado)
python scripts/benchmark/metricas.py --run ampliado --tag v1                                 # DEV y DEV sin in-sample del LSTM v1
# HOLDOUT: una sola vez por tag; metricas.py se niega si manifest.json ya registra el uso
python scripts/benchmark/puntuar.py --run ampliado --tag v1_holdout --holdout
python scripts/benchmark/metricas.py --run ampliado --tag v1_holdout --holdout              # registra fecha y sha256 en manifest["holdout_usos"]
# Gate de promocion de RF-21 (lo que corre el scheduler tras un reentrenamiento), sin pipeline ni Postgres
python scripts/benchmark/gate_promocion.py --candidato RAIZ_CANDIDATO --vigente .            # ~7 min: dos puntuar.py + decision
```
