# Mapa de dependencias reales: 12 notebooks (Fase1-6 + Auditoria1-6)

Sesión de auditoría 100% read-only: 3 agentes de exploración leyeron el JSON crudo de los 12 `.ipynb`, ningún cell fue ejecutado, ningún archivo modificado. Objetivo: dar al autor un orden de ejecución verificado para correr manualmente en Jupyter, en vez de un orden supuesto ("proceso primero, auditoría después").

Contexto: corrida completa manual de Fase1-6 + Auditoria1-6 sobre `data/clue_combinado.json`, en el marco de RF-21 (ver `rf21_metricas_hotswap.md`, `rf21_prep_corrida_real_ejecutada.md`) — el camino de promoción real de modelos (hot-swap con un modelo genuinamente nuevo) sigue pendiente de esta corrida.

## Tabla de dependencias verificada (I/O real leído del código, no supuesto)

Todos los paths resueltos a partir de las constantes reales de cada notebook (`DATA_PATH`, `MODEL_DIR`, `sc.REPO_DIR`, etc. — vía `_score_common.py`/`_audit_common.py` donde aplica), relativos a la raíz del repo.

| Notebook | Inputs (path) | Origen del input | Outputs (path) |
|---|---|---|---|
| **Fase1_analisis** | `data/clue_combinado.json` | crudo/externo (no generado por ningún notebook) | `data/user_profile_entropy.csv` |
| **Fase2_limpieza** | `data/clue_combinado.json` | crudo/externo | `data/processed/clean_{valid,low_activity,service_account,anonymous_ip}_NNN.parquet` |
| | `data/user_profile_entropy.csv` | **Fase1** | |
| **Fase3_engineering** | `data/processed/clean_valid_*.parquet` | **Fase2** | `data/feature/type_encoding.pkl` |
| | `data/processed/clean_low_activity_*.parquet` | **Fase2** | `data/feature/lstm_sequences.npy` |
| | (NO usa `clean_service_account_*`/`clean_anonymous_ip_*`, aunque Fase2 los produce) | | `data/feature/sequence_uid_map.pkl`, `scaler_lstm.pkl`, `isoforest_features.parquet`, `scaler_isoforest.pkl` |
| **Fase4_forest** | `data/feature/isoforest_features.parquet` | **Fase3** | `scripts/models/isolation_forest.joblib` |
| | | | `scripts/models/isoforest_test_results.parquet` |
| **Fase5_autoencoders** | `data/feature/lstm_sequences.npy`, `sequence_uid_map.pkl`, `type_encoding.pkl`, `scaler_lstm.pkl` | **Fase3** | `scripts/models/lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl`, `lstm_test_results.parquet` |
| **Auditoria1_usuarios_faltantes** | `data/user_profile_entropy.csv` | **Fase1** | `reports/auditoria_pre_score_hibrido/01_usuarios_faltantes/uids_faltantes.csv` |
| | `data/feature/sequence_uid_map.pkl` | **Fase3** | |
| | `data/processed/clean_valid_*.parquet` | **Fase2** | |
| **Auditoria2_cobertura_cruzada** | `data/user_profile_entropy.csv` | **Fase1** | `reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv` |
| | `data/processed/clean_anonymous_ip_001.parquet` | **Fase2** | `.../cobertura_por_categoria.png` |
| | `data/feature/isoforest_features.parquet`, `sequence_uid_map.pkl` | **Fase3** | |
| **Auditoria3_normalizacion_scores** | `scripts/models/isolation_forest.joblib`, `isoforest_test_results.parquet` | **Fase4** | `reports/auditoria_pre_score_hibrido/03_normalizacion_scores/*.csv` (3 archivos) |
| | `data/feature/isoforest_features.parquet`, `lstm_sequences.npy`, `sequence_uid_map.pkl`, `scaler_lstm.pkl` | **Fase3** | |
| | `scripts/models/lstm_split_users.pkl`, `lstm_autoencoder.keras`, `lstm_threshold.pkl` | **Fase5** | |
| **Auditoria4_train_val_loss** | `data/feature/lstm_sequences.npy`, `sequence_uid_map.pkl`, `scaler_lstm.pkl` | **Fase3** | `reports/auditoria_pre_score_hibrido/04_train_val_loss/*` |
| | `scripts/models/lstm_split_users.pkl`, `lstm_autoencoder.keras` | **Fase5** | |
| **Auditoria5_muestra_cualitativa** | `data/feature/type_encoding.pkl`, `lstm_sequences.npy`, `sequence_uid_map.pkl`, `scaler_lstm.pkl` | **Fase3** | `reports/auditoria_pre_score_hibrido/05_muestra_cualitativa/muestra_cualitativa.csv` |
| | `scripts/models/lstm_split_users.pkl`, `lstm_autoencoder.keras` | **Fase5** | |
| **Auditoria6_baseline_zscore** | `data/feature/isoforest_features.parquet` | **Fase3** | `reports/auditoria_pre_score_hibrido/06_baseline_zscore/*.csv` (2 archivos) |
| | `scripts/models/isoforest_test_results.parquet` | **Fase4** | |
| **Fase6_score_hibrido** | `data/user_profile_entropy.csv` | **Fase1** | `data/processed/score_hibrido/{isoforest_risk_full,lstm_risk_full}.parquet`, `resumen_normalizacion_full.csv` |
| | `data/feature/sequence_uid_map.pkl`, `isoforest_features.parquet`, `lstm_sequences.npy`, `scaler_lstm.pkl`, `scaler_isoforest.pkl` | **Fase3** | `data/processed/score_hibrido/score_hibrido_final.{parquet,csv}` |
| | `scripts/models/isolation_forest.joblib` | **Fase4** | `models/score_hibrido/config_score_hibrido.json` |
| | `scripts/models/lstm_split_users.pkl`, `lstm_autoencoder.keras`, `lstm_threshold.pkl` | **Fase5** | `reports/score_hibrido/*` (8 archivos: `sweep_w_iso`, `resumen_metodos_combinacion`, `ejemplo_usuarios_paso_a`, `resumen_normalizacion_full`, `gap_calibracion`, `ejemplos_decaimiento`, `nivel_sugerido_counts`, `piso_comparacion`, `nivel_sugerido_por_cobertura`) |
| | **`reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv`** (celda 37) | **Auditoria2** ← confirmado, path idéntico byte a byte a lo que escribe Auditoria2 | |

Sin lecturas condicionales/con flag de debug en ningún notebook — única excepción: fallback a `.csv` en Fase2 si `to_parquet` falla en algún chunk (no se disparó en la corrida ya hecha, ver `rf21_prep_corrida_real_ejecutada.md`).

## Grafo de dependencias

```
data/clue_combinado.json (crudo)
  └─→ Fase1 ──┬─→ Fase2 ─→ Fase3 ─┬─→ Fase4 ─┬─────────→ Auditoria3
              │                    ├─→ Fase5 ─┤ (necesita Fase4+Fase5)
              │                    │          ├─→ Auditoria4
              │                    │          └─→ Auditoria5
              │                    ├─→ Auditoria1
              │                    ├─→ Auditoria2 ──→ Fase6 (celda 37)
              │                    └─→ Auditoria6 (con Fase4)
              │
              └─→ (output de Fase1 usado directo también por Auditoria1, Auditoria2, Fase6)

Fase6 además depende directo de: Fase3 (5 artefactos), Fase4, Fase5
```

**Único caso proceso←auditoría (ya conocido, confirmado): Fase6 depende de Auditoria2.** Ningún otro notebook de proceso depende de un notebook de auditoría, y ningún notebook de auditoría depende de otro notebook de auditoría — todos sus inputs vienen de Fase1-5 o son crudos.

**Notebooks de auditoría con orden flexible** (sin dependencia rígida entre sí, listos apenas su input de Fase1-5 exista):
- **Auditoria1** y **Auditoria2**: listos apenas termina Fase3 (no necesitan Fase4/Fase5). Auditoria2 tiene además un límite superior fijo: debe estar antes de Fase6.
- **Auditoria6**: lista apenas termina Fase4 (no necesita Fase5).
- **Auditoria4** y **Auditoria5**: listas apenas termina Fase5 (no necesitan Fase4).
- **Auditoria3**: la única de las 6 que necesita ambos modelos — Fase4 + Fase5.

**Fase4 y Fase5 son mutuamente independientes** (ambas parten solo de Fase3) — orden entre ellas intercambiable.

## Orden de ejecución recomendado (secuencia lineal válida, lista para seguir en Jupyter)

1. `Fase1_analisis.ipynb`
2. `Fase2_limpieza.ipynb`
3. `Fase3_engineering.ipynb`
4. `Fase4_forest.ipynb`
5. `Fase5_autoencoders.ipynb`
6. `Auditoria1_usuarios_faltantes.ipynb`
7. `Auditoria2_cobertura_cruzada.ipynb` *(obligatorio antes del paso 12)*
8. `Auditoria3_normalizacion_scores.ipynb`
9. `Auditoria4_train_val_loss.ipynb`
10. `Auditoria5_muestra_cualitativa.ipynb`
11. `Auditoria6_baseline_zscore.ipynb`
12. `Fase6_score_hibrido.ipynb` *(último — depende de pasos 1, 3, 4, 5, 7)*

Los pasos 6-11 son flexibles en orden interno entre sí (ver sección anterior), pero todos deben ir después del paso 5 y antes del paso 12; excepción: Auditoria6 (paso 11) solo exige estar después del paso 4, podría adelantarse.
