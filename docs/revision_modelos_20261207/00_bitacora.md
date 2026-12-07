# Bitácora: revisión de los modelos vigentes (07/12/2026)

Rama `etiquetado/matriz-confusion`. Una línea por paso: hora (ART), qué, comando o fuente, resultado.

| hora | fase | qué | fuente | resultado |
|---|---|---|---|---|
| 09:51 | — | recordatorio cada 20 min creado | CronCreate `3,23,43 * * * *` | activo |
| 09:52 | A1 | diff de código desplegado contra HEAD | `git diff --stat a8d2365 HEAD -- api scripts/_score_common.py scripts/_audit_common.py scripts/benchmark models` | 15 archivos; en `api/app/scoring` solo docstrings y comentarios, más el retiro del proveedor IAM `mock`. Nada del scoring |
| 09:52 | A2 | releases en S3 | `aws s3 ls s3://pfi-ueba-deploy-<cuenta>/releases/` | última: `20261116-165354-75f9703` (nombre anterior a la reescritura del historial; 75f9703 → a8d2365 según `G:/pfi/limpieza_historial/commit-map_viejo_a_nuevo.txt`) |
| 09:52 | A2 | integridad del tar | `sha256sum release.tar.gz` contra `release.tar.gz.sha256`; `sha256sum -c SHA256SUMS` | iguales (dd7fbba7…); SHA256SUMS OK |
| 09:52 | A2 | código de la release contra `git archive a8d2365` | `diff -rq` de `api/`, `_score_common.py` y `_audit_common.py` | sin diferencias |
| 09:52 | A2 | artefactos de la release contra los locales | `python scripts/revision/a2_integridad_release.py data/sandbox/20261207/aws/release` | 13 de 13 iguales (manifest = tar = disco) |
| 09:54 | A3 | autorización del autor: «Sí, con replay chico» | AskUserQuestion | — |
| 09:57 | A3 | secuencia de replay | `scripts/revision/a3_preparar_eventos.py` | C224, 684 eventos, 6 días, 11 KB gz |
| 09:58 | A3 | replay local (sin config) | `scripts/revision/a3_replay.py` | 684 eventos; alto 77, medio 603, bajo 4; sha f801b35e (dos corridas iguales) |
| 09:58 | A3 | EC2 prendida | `infra/deploy/prender.ps1` | running, SSM Online, `/health/ready` 200 |
| 10:01 | A3 | inventario y replay en la EC2 | SSM `AWS-RunShellScript` (`a3_ssm_params.json`) | release 75f9703 activa; artefactos iguales; sin flags del modelo; umbrales 40/70/90 |
| 10:01 | A3 | comparación local y EC2 | `scripts/revision/a3_comparar.py` | 0 diferencias de nivel; 7 scores con Δ de hasta 0,387 |
| 10:05 | A3 | causa de las Δ | `scripts/revision/a3_raw_iso.py` en los dos lados | `decision_function` difiere en el último bit; 190 empates en `iso_train_reference` |
| 10:06 | A3 | EC2 apagada | `apagar.ps1` + `estado.ps1` | stopped confirmado (8 min prendida) |
| 10:07 | B0 | métricas de `reports/matriz_confusion/` en inglés (precision, recall, specificity, npv, f1, accuracy; TP/FP/FN/TN) y parámetros `--clave`, `--salida` y `--alertas-esperadas` | `matriz_confusion.py matriz` y comparación con `git show HEAD:` (`pd.testing.assert_frame_equal`) | 7 CSV con valores idénticos; `etiquetas_finales.csv` sin cambios |
