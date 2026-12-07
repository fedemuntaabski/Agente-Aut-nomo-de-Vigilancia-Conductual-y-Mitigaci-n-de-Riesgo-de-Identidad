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
