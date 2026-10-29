# Evaluación con datos reales (CLUE-LDS)

Solo días reales. Los escenarios construidos (S1 sustitución de cuenta, S2 exfiltración inyectada, S3 fuera de
horario, S4-S7 controlados) se retiraron el 29/10 por decisión del autor
(`docs/revision_modelos_20261028/36_revision_escenarios.md` §6). La detección con ataques reales se mide en LANL 2015
(red team humano, `scripts/lanl/`).

Solo lectura: no reentrena, no toca artefactos, Redis ni Postgres. Salidas en `data/benchmark/<run>/` (gitignorado).
Desde la raíz del repo, con el `.venv`:

```
python scripts/benchmark/generar_split.py --run ampliado --seed 42            # manifest.json: usuarios DEV 63 / HOLDOUT 60
python scripts/benchmark/puntuar.py --run ampliado --tag v1                   # ~3 min: scores_v1.parquet (días post-corte DEV)
python scripts/benchmark/gate_promocion.py --candidato RAIZ --vigente .       # gate de RF-21: dos puntuar.py + decisión
```

- `generar_split.py` reproduce la partición DEV/HOLDOUT ya usada y se niega a escribir una distinta.
- `puntuar.py --artifacts-dir RAIZ --tag candidato`: `RAIZ` replica el layout del repo (`scripts/models/`,
  `data/feature/`, `models/score_hibrido/`); imprime la paridad contra las salidas offline del mismo set
  (Fase5/Fase6) y verifica que los artefactos no cambien (SHA-256 antes/después).
- HOLDOUT (`--holdout`) ya fue usado: no se vuelve a mirar.
- Gate de RF-21 (`api/app/scoring/metricas_service.py`): promueve si la FPR ≥ alto en días reales DEV y el p90 de
  esa FPR por semana del candidato no superan los del vigente + 0,01.
- `clasificacion.py`: matriz de confusión y tasas para etiquetas reales (lo usa `scripts/lanl/clasificacion_lanl.py`).

```
SUPABASE_DB_URL= python -m pytest api/tests/test_clasificacion_benchmark.py api/tests/test_gate_promocion.py
```
