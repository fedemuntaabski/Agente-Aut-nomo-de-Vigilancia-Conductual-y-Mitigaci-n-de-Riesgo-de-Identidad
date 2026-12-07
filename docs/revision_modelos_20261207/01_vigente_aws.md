# A. Qué corre exactamente en AWS

Fuentes: bitácora (`00_bitacora.md`), 07/12/2026.

## A1. Código

Entre el commit de la release (`a8d2365`, antes `75f9703`) y HEAD, en `api/`, `scripts/_score_common.py`, `scripts/_audit_common.py`, `scripts/benchmark/` y `models/` cambiaron 15 archivos (`git diff --stat a8d2365 HEAD`). Los cambios en `api/app/scoring/`:

- `auth.py`, `notifications.py`, `novedad_service.py`, `ubicacion_service.py` y `features.py`: solo docstrings y comentarios; se sacaron referencias a documentos de proceso.
- `iam_providers.py` y `config_store.py`: se retiró el proveedor IAM `mock`.

**Ninguno cambia el scoring.** Lo que se mide localmente con HEAD equivale a la release.

## A2. Release en S3

| dato | valor | fuente |
|---|---|---|
| release | `20261116-165354-75f9703` | `releases/` del bucket de deploy; `manifest.json` |
| commit | `75f9703` = `a8d2365` tras la reescritura del historial | `manifest.json`; `commit-map_viejo_a_nuevo.txt` |
| integridad del paquete | sha256 `dd7fbba7…` igual al publicado; `SHA256SUMS` OK | `sha256sum` |
| código | idéntico a `git archive a8d2365` (`api/`, `_score_common.py`, `_audit_common.py`) | `diff -rq` |
| artefactos | 13 de 13 iguales a los locales: IF, scalers, `type_encoding`, `config_score_hibrido.json`, `iso_train_reference`, `iso_calibracion.json`, LSTM y opcionales | `scripts/revision/a2_integridad_release.py` |

Conclusión parcial: **lo desplegado = commit a8d2365 + los artefactos locales actuales.** Falta saber qué configuración (`SCORING_*`) usa la instancia: eso se ve en A3.

## A3. EC2

Pendiente (requiere autorización del autor).
