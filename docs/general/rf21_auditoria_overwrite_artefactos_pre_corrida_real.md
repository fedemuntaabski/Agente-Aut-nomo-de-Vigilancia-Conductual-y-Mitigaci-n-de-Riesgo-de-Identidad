# Auditoría overwrite de artefactos — Fase1-6 pre corrida real sobre `clue_combinado.json`

Sesión **100% de solo lectura**: ningún notebook ejecutado, ninguna celda
corrida, ningún archivo de `scripts/models/`, `data/feature/`,
`models/score_hibrido/` ni `data/processed/` modificado o borrado. Se leyó el
código fuente completo de `Fase1_analisis.ipynb` → `Fase6_score_hibrido.ipynb`,
`scripts/_score_common.py`, `scripts/_audit_common.py`,
`scripts/export_clue_combinado.py`, `scripts/export_train_references.py`,
`api/app/scoring/artifacts.py`, y se hizo `stat` de todo archivo relevante en
disco.

Motivo: se viene la primera corrida real de Fase1-6 sobre
`clue_combinado.json`. Pregunta puntual del autor: los artefactos en disco de
la corrida anterior (sobre `clue.json`) — que son los mismos que
`api/app/scoring/artifacts.py` carga en vivo — ¿podrían hacer que algún
notebook se salte el recálculo, o fallar al sobreescribir?

Documento hermano: `docs/general/auditoria_calidad_fase1_6_pre_corrida_real.md`
(correctitud/metodología/performance de cada fase). Este documento no repite
esos hallazgos — cubre exclusivamente mecánica de overwrite, cache-skip, y
estado real de disco.

## Respuesta corta

**No hay ninguna lógica de "saltar si ya existe" en todo el pipeline.** Cero
matches en un sweep de `os.path.exists`, `.exists()`, `cache`, `skip`,
`ya existe` sobre las 6 fases y los 2 módulos compartidos. Todo write
(`to_csv`, `to_parquet`, `joblib.dump`, `pickle.dump`, `.save()` de keras,
`open(...,"w"/"wb")`) sobreescribe incondicionalmente, sin importar qué haya
en disco. **El pipeline no va a fallar por overwrite ni a saltarse ningún
recálculo.** El riesgo real no es técnico-de-escritura, es de **residuos que
sobreviven** al re-cálculo (ver sección de riesgo) y de **archivos que la
API ya tiene cargados en memoria** quedando reemplazados sin ningún paso de
staging/versionado.

## Tabla de I/O — quién escribe, quién lee, modo, guard

| Archivo | Escribe | Lee | Modo | Guard |
|---|---|---|---|---|
| `data/clue.json` | (externo/raw) | Fase1, Fase2 | — | n/a, solo lectura |
| `data/clue_combinado.json` | `export_clue_combinado.py` (`open(...,"wb")`) | ninguna fase todavía (no wireado) | overwrite incondicional | ninguno |
| `data/user_profile_entropy.csv` | Fase1 (`to_csv`) | Fase2, Fase6, Auditoria1, Auditoria2 | overwrite incondicional | ninguno |
| `data/processed/clean_valid_{NNN}.parquet` | Fase2 `flush_buffer` (contador arranca en 0 cada corrida) | Fase3 (glob), Auditoria1 (glob) | overwrite de lo que escribe esta corrida; **no borra sobrantes de una corrida anterior con más chunks** | ninguno — ver riesgo abajo |
| `data/processed/clean_low_activity_{NNN}.parquet` | ídem | Fase3 (glob) | ídem | ninguno |
| `data/processed/clean_service_account_{NNN}.parquet` | ídem | no consumido downstream (solo verificación Fase2) | ídem | ninguno |
| `data/processed/clean_anonymous_ip_{NNN}.parquet` | ídem | Auditoria2 (hardcoded a `_001`) | ídem | ninguno |
| `data/processed/clean_*.csv` (fallback) | Fase2 `flush_buffer`, except-branch | no leído por nadie | overwrite incondicional | try/except es fallback de formato de escritura, no de existencia |
| `data/feature/type_encoding.pkl` | Fase3 | Fase5, Auditoria5 | overwrite incondicional | ninguno |
| `data/feature/lstm_sequences.npy` | Fase3 | Fase5 | overwrite incondicional | ninguno |
| `data/feature/sequence_uid_map.pkl` | Fase3 | Fase5, Fase6, Auditoria1, Auditoria2 | overwrite incondicional | ninguno |
| `data/feature/scaler_lstm.pkl` | Fase3 | Fase5, `_audit_common.py` | overwrite incondicional | ninguno |
| `data/feature/isoforest_features.parquet` | Fase3 | Fase4, Fase6, Auditoria3, Auditoria6, Auditoria2 | overwrite incondicional | ninguno |
| `data/feature/scaler_isoforest.pkl` | Fase3 | Fase6 | overwrite incondicional | ninguno |
| `scripts/models/isolation_forest.joblib` | Fase4 | Fase6, Auditoria3 | overwrite incondicional | ninguno |
| `scripts/models/isoforest_test_results.parquet` | Fase4 | Auditoria3, Auditoria6 | overwrite incondicional | ninguno |
| `scripts/models/lstm_autoencoder.keras` | Fase5 (`.save`) | `_audit_common.py` → Fase6, Auditoria3, Auditoria4, Auditoria5 | overwrite incondicional | ninguno |
| `scripts/models/lstm_threshold.pkl` | Fase5 | Fase6, Auditoria3 | overwrite incondicional | ninguno |
| `scripts/models/lstm_split_users.pkl` | Fase5 | `_audit_common.py` → Fase6, Auditoria3-5 | overwrite incondicional | ninguno |
| `scripts/models/lstm_test_results.parquet` | Fase5 | nadie todavía (documentado para `metricas_service.py`) | overwrite incondicional | ninguno |
| `data/processed/score_hibrido/isoforest_risk_full.parquet` | Fase6 | `export_train_references.py` | overwrite incondicional | ninguno |
| `data/processed/score_hibrido/lstm_risk_full.parquet` | Fase6 | `export_train_references.py` | overwrite incondicional | ninguno |
| `data/processed/score_hibrido/resumen_normalizacion_full.csv` | Fase6 (2 celdas, mismo path) | nadie | overwrite incondicional | ninguno |
| `data/processed/score_hibrido/score_hibrido_final.parquet` / `.csv` | Fase6 | dashboard (fuera del pipeline) | overwrite incondicional | ninguno |
| `models/score_hibrido/config_score_hibrido.json` | **Fase6 Y `export_train_references.py`, independientes** | servicio de scoring en runtime | overwrite incondicional en ambos — gana el que corra último | ninguno |
| `models/score_hibrido/iso_train_reference.pkl` | `export_train_references.py` | servicio de scoring en runtime | overwrite incondicional | ninguno |
| `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` | `export_train_references.py` | servicio de scoring en runtime | overwrite incondicional | ninguno |
| `reports/score_hibrido/*.csv` (7 archivos, Fase6 celdas 21/39) | Fase6 | nadie | overwrite incondicional | ninguno |
| `reports/auditoria_pre_score_hibrido/**/*.csv, *.png` | Auditoria1-6 | Fase6 celda 37 lee `tabla_cobertura.csv` de Auditoria2 | overwrite incondicional | ninguno — ver dependencia de orden abajo |

`_score_common.py` y `_audit_common.py`: **cero writes**, confirmado por
lectura completa — solo helpers puros o loaders en modo `"rb"`.

## Estado de disco (hoy, antes de la corrida)

### Datasets crudos

| path | existe | tamaño | mtime |
|---|---|---|---|
| `data/clue.json` | sí | ~13.8 GB | 2022-10-01 |
| `data/clue_combinado.json` | **no** | — | — |

### `scripts/models/`

| path | tamaño | mtime |
|---|---|---|
| `isolation_forest.joblib` | 1.8 MB | 2026-08-02 14:23 |
| `isoforest_test_results.parquet` | 119 KB | 2026-08-02 14:23 |
| `lstm_autoencoder.keras` | 854 KB | 2026-08-02 14:52 |
| `lstm_split_users.pkl` | 40 KB | 2026-08-02 14:52 |
| `lstm_threshold.pkl` | 116 B | 2026-08-02 14:52 |

`lstm_test_results.parquet`: **no existe en ningún lado del repo** — no es
residuo viejo, es output nuevo (RF-21) que nunca se generó todavía.

### `data/feature/`

| path | tamaño | mtime |
|---|---|---|
| `isoforest_features.parquet` | 980 KB | 2026-08-02 14:22 |
| `scaler_isoforest.pkl` | 858 B | 2026-08-02 14:22 |
| `scaler_lstm.pkl` | 641 B | 2026-08-02 14:21 |
| `type_encoding.pkl` | 943 B | 2026-08-02 14:20 |
| `sequence_uid_map.pkl` | 340 KB | 2026-08-02 14:21 |
| `lstm_sequences.npy` | 518 MB | 2026-08-02 14:21 |

### `data/processed/` (104 archivos `clean_*.parquet`, 2026-08-02 13:46–13:59)

- `clean_valid_001..017.parquet` (17 archivos)
- `clean_service_account_001..084.parquet` (84 archivos)
- `clean_low_activity_001.parquet`
- `clean_anonymous_ip_001.parquet`

### `data/processed/score_hibrido/` y `models/score_hibrido/`

Todos existen, fechas 2026-08-02 (Fase6) y 2026-07-17/2026-08-05
(`export_train_references.py`, `config_score_hibrido.json`).

### `data/user_profile_entropy.csv`

Existe, 55 KB, 2026-07-17.

## Los 9 paths que `api/app/scoring/artifacts.py` carga en vivo

```python
ARTIFACT_PATHS = {
    "isolation_forest": scripts/models/isolation_forest.joblib,
    "lstm_autoencoder": scripts/models/lstm_autoencoder.keras,
    "scaler_isoforest": data/feature/scaler_isoforest.pkl,
    "scaler_lstm": data/feature/scaler_lstm.pkl,
    "type_encoding": data/feature/type_encoding.pkl,
    "lstm_threshold": scripts/models/lstm_threshold.pkl,
    "config_score_hibrido": models/score_hibrido/config_score_hibrido.json,
    "iso_train_reference": models/score_hibrido/iso_train_reference.pkl,
    "lstm_user_mean_error_train_reference": models/score_hibrido/lstm_user_mean_error_train_reference.pkl,
}
```

**Los 9 existen hoy en disco y quedarían sobreescritos por la corrida.** Es
justo lo que ya advierte `CLAUDE.md` ("confirmar con el autor... ya que
sobreescribe `scripts/models/*`"). El dato nuevo de esta auditoría: **no hay
ningún guard técnico que lo frene** — el overwrite es directo, sin staging,
sin versión, sin atomicidad entre los 9 archivos. Una corrida que se corta a
mitad de camino puede dejar, por ejemplo, `isolation_forest.joblib` nuevo
conviviendo con `scaler_isoforest.pkl` viejo. (`isoforest_test_results.parquet`
no está en esta lista — es diagnóstico de notebook, no lo carga la API.)

## Riesgo real 1 — chunks residuales de Fase2

`flush_buffer` (Fase2) nombra los parquets con un contador que arranca en 0
en cada corrida:

```python
chunk_counters = {k: 0 for k in buffers}

def flush_buffer(category):
    if not buffers[category]:
        return
    df_chunk = pd.DataFrame(buffers[category])
    chunk_counters[category] += 1
    out_path = OUTPUT_DIR / f'clean_{category}_{chunk_counters[category]:03d}.parquet'
    try:
        df_chunk.to_parquet(out_path, index=False)
    except Exception:
        df_chunk.to_csv(out_path.with_suffix('.csv'), index=False)
    buffers[category] = []
```

Si la corrida sobre `clue_combinado.json` genera, en alguna categoría, menos
chunks que la corrida vieja sobre `clue.json` (hoy: 17 en `valid`, 84 en
`service_account`), los archivos `_018`, `_019`... de la corrida vieja
**no se borran** y siguen ahí. Fase3 los ingiere igual vía
`glob.glob('clean_valid_*.parquet')` — mezcla filas de `clue.json` con filas
de `clue_combinado.json` sin ningún error ni warning. `clue_combinado.json`
es un superset de `clue.json` (agrega, no reemplaza), así que en total los
conteos deberían crecer — pero eso no garantiza que **cada categoría**
individual crezca o se mantenga igual, así que el riesgo no puede
descartarse solo por eso.

## Riesgo real 2 — hardcode de `clue.json`, no wireado a `clue_combinado.json`

Ni Fase1 ni Fase2 apuntan hoy al archivo nuevo — ambas hardcodean de forma
**independiente**:

- `Fase1_analisis.ipynb`: `DATA_PATH = Path('../data/clue.json')`
- `Fase2_limpieza.ipynb`: `DATA_PATH = Path('../data/clue.json')` (constante
  propia, no importada de Fase1 — los notebooks no comparten estado)

`export_clue_combinado.py` imprime al final una instrucción manual que
**solo menciona editar Fase1** — no advierte que Fase2 tiene su propio
hardcode separado. Editar uno y olvidar el otro deja Fase2+ corriendo
sobre `clue.json` viejo aunque Fase1 ya esté apuntando al nuevo.

## Riesgo real 3 — dependencia de orden Fase6 ↔ Auditoria2

Fase6 celda 37 lee `reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/
tabla_cobertura.csv` (producido por Auditoria2) y corre asserts contra
números ya conocidos (`n_completa == 234`, etc.). Si Auditoria2 no se
re-corre antes de Fase6 sobre los datos nuevos, esos asserts validan contra
números viejos, o fallan con `FileNotFoundError` sin catch si el reporte
directamente no existe todavía.

## Riesgo real 4 — doble escritor de `config_score_hibrido.json`

Fase6 celda 35 y `export_train_references.py` escriben el mismo path de
forma independiente. Sin orden garantizado entre ambos, gana el que corra
último — no rompe nada técnicamente pero es una fuente fácil de confusión
si se corren fuera de secuencia.

## Conclusión

**No hace falta borrar nada para que la escritura funcione** — el pipeline
sobreescribe todo con nombre fijo de forma limpia e incondicional, sin
ningún check que bloquee o salte un archivo existente. Pero sí conviene
actuar antes de correr, por los riesgos de arriba, no por riesgo de fallo
de escritura:

- **Recomendado, costo bajo** — vaciar o mover `data/processed/clean_*.parquet`
  antes de re-correr Fase2, para eliminar el riesgo de chunks residuales
  (Riesgo 1).
- **Recomendado, coordinación no técnica** — confirmar con el autor antes de
  correr (ya lo pide `CLAUDE.md`), y considerar respaldar
  `scripts/models/*`, `data/feature/*.pkl`, `models/score_hibrido/*.pkl`
  fuera del repo antes de correr — no porque el pipeline vaya a fallar, sino
  porque el overwrite de los 9 paths que usa la API en vivo es directo y no
  atómico (sección anterior), y sin backup no hay vuelta atrás si algo sale
  mal a mitad de la corrida real.
- **Operativo, sin tocar código** — correr Fase1→Fase6 de punta a punta en
  orden ("Restart & Run All"), no fases sueltas: resuelve a la vez el
  hardcode de Fase2 (Riesgo 2, hay que editar los 2 `DATA_PATH` antes de
  arrancar) y la dependencia de orden con Auditoria2 (Riesgo 3 — correr
  Auditoria2 antes de Fase6, con los artefactos ya frescos de Fase2/3/4).
- **No hace falta tocar nada de esto**: `scripts/models/*`, `data/feature/*`,
  `models/score_hibrido/*` — todos usan nombre fijo, se sobreescriben solos
  de forma completa y consistente en cada corrida, sin acumulación de
  residuos.

Checklist accionable antes de correr:

1. Vaciar/mover `data/processed/clean_*.parquet` (104 archivos actuales).
2. Backup fuera del repo de los 9 paths que carga `artifacts.py` (o de
   `scripts/models/`, `data/feature/`, `models/score_hibrido/` completos).
3. Editar `DATA_PATH` en **ambos** Fase1 y Fase2 (no solo Fase1) a
   `clue_combinado.json`.
4. Correr Fase1→Fase6 de punta a punta, y Auditoria2 antes de Fase6.
5. No hace falta borrar `scripts/models/*`, `data/feature/*.pkl`,
   `models/score_hibrido/*.pkl` — el overwrite ya es limpio.
