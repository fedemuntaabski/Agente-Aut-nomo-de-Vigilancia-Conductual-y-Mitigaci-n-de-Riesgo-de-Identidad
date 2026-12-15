# Datasets

Los datos no se incluyen en este repositorio (`/data/` está en `.gitignore`).

## CLUE-LDS (entrenamiento y benchmark)
Landauer, M.; Skopik, F.; Höld, G.; Wurzenberger, M. (2022). *Cloud-based User Entity Behavior Analytics Log Data Set*. Zenodo. https://doi.org/10.5281/zenodo.7119953
Licencia: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Datos reales de la plataforma hBOX (Huemer Group, Viena), 2017-2022, identificadores seudonimizados, sin etiquetas de ataque.
Cambios: limpieza y clasificación por uid, agregado usuario-día y secuencias de 50 eventos. Los modelos de `scripts/models/` y `models/` derivan de estos datos.

## DARPA OpTC (solo evaluación, piloto de transferencia)
Operationally Transparent Cyber (OpTC). Publicado por DARPA en dominio público (Distribution A, "as-is"). https://ieee-dataport.org/open-access/operationally-transparent-cyber-optc · https://github.com/FiveDirections/OpTC-data
Uso: subconjunto del host rango AIA-501-525, eCAR del 24/09/2019 (día de ataque, ground truth `OpTCRedTeamGroundTruth.pdf`, Day 2) y tres trozos benignos (19, 21 y 22/09). No se usa para entrenar ni se redistribuye.
Cambios: `scripts/optc/extraer_ecar.py` traduce los eventos al vocabulario de CLUE-LDS y descarta cuentas de sistema; salidas en `data/optc/`. Controles A (deduplicación por minuto) y B (línea base propia): `scripts/optc/extraer_ecar_detalle.py` y `scripts/optc/controles_optc.py`, con salidas en `data/sandbox/` (no versionado). Resultados en `docs/piloto_optc.md`.

## HEIAuthRisk e IAM-UEBA (solo evaluación de la regla de ubicación)
No se usan para entrenar ni se redistribuyen; se obtienen de su fuente.
- HEIAuthRisk (Pena, Quincozes y Miani, 2026): logins reales de dos universidades, seudonimizados. Zenodo 24125312 (https://github.com/salomaopena/HEIAuthRisk). Licencia CC BY-NC 4.0. Detalle en `docs/data/heiauthrisk.md`.
- IAM-UEBA (Mayor Gallego et al., 2026): auditoría de una plataforma IAM/SSO en producción. https://doi.org/10.5281/zenodo.22871318. Licencia CC BY 4.0, con prohibición de re-identificar. Detalle en `docs/data/iam_ueba.md`.

## Evaluados y no usados
LANL (anonimización excesiva), RUU (acuerdo de uso, sitio sin respuesta), TWOS (disponibilidad sin confirmar), WUIL (masqueraders por scripts), DARPA TC E3/E5 (grafos de procedencia), OTRF Security Datasets, IBM Cloud Console. Detalle en `Datasets reales complementarios a CLUE-LDS.md`.
