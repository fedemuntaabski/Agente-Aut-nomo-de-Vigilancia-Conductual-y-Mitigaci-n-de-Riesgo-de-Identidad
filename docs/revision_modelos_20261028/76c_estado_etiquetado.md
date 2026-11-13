# Estado del `/goal` de etiquetado

Actualizado: 12/11.

- **Hecho:** F0 a F6. 403 casos etiquetados (17 `merece_revision`, 1 `no_se_puede_saber`, 385 `no_merece`), consistencia propia medida, etiquetas congeladas.
- **En curso:** F7, abrir la clave y cruzar (`scripts/etiquetado/cruzar.py`).
- **Pendiente:** F8 paquete del analista, F9 cierre.
- **Procesos vivos:** ninguno.
- **Clave:** `data/sandbox/20261111/etiquetado/clave.csv`. Se abre recién después del commit de congelado; verificar antes su SHA-256 contra `76b_`.
- **Etiquetas:** `docs/revision_modelos_20261028/etiquetado/etiquetas_claude.csv` (no se tocan más).
- **Próximo paso exacto:** escribir `cruzar.py`, verificar el hash de la clave, correrlo y copiar `clave.csv` a `docs/revision_modelos_20261028/etiquetado/`.
