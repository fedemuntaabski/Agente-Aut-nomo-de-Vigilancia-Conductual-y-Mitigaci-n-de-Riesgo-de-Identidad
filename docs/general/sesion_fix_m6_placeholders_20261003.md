# Fix M6 (cont.): placeholders de password, docs vivos, snapshot audit — 2026-10-03

Rama `fix/m6-login-defaults`. Sin commits ni push.

## Código
- `api/app/scoring/auth.py`: constante `PASSWORDS_PLACEHOLDER = ("TU_PASSWORD_ACA", "PLACEHOLDER_CARGAR_MANUALMENTE")`; `_password_configurada` también rechaza esos valores (mismo warning en log, mismo 401 genérico, con o sin `SCORING_STRICT_AUTH`).
- `api/tests/test_auth_login.py`: `test_env_var_placeholder_se_rechaza` (strict None/"1" × 2 placeholders × admin/operador = 8 casos).

## Docs
Actualizados (vivos, decían `admin/admin` o no mencionaban el rechazo):
- `docs/general/guion_demo_50porciento_1.md`, `docs/general/manual_demo_18082026.md`: paso de login de la demo usa la `ADMIN_PASSWORD` propia de `.env`.
- `docs/general/estado_casos_de_uso.md`: ya no dice credencial `admin`/`admin`.
- `docs/verificacion/00_resumen.md` (fila RNF-03): defaults ya rechazados.
- `docs/analisis-integracion-iam.md` (2 líneas): M6 con rechazo de defaults.
- `infra/README.md`, `CLAUDE.md`: mencionan los placeholders rechazados.
- `docs/audit-github-actions.md`: edición de la sesión anterior revertida (`git checkout`); nota inicial "Snapshot histórico, desactualizado. Ver docs/propuesta-ci-minimo.md."

Sin cambios (ya correctos): `README.md`, `.env.example`, `api/.env.example`, `infra/secrets.tf`.

No tocados a propósito (archivados o informes fechados): `sesiones_N.md`, `docs/archivo/**` (incl. `demo_50/` y su guion/manual), `docs/verificacion/02_cu02.md`, `docs/infra/revision_terraform_20260929.md`, `docs/api/hallazgos_api_*.md`, `docs/api/review_funcionamiento_api.md` (2026-08-02), `docs/general/diagnostico_*`, `preguntas_abiertas_*`, `puntos_criticos_demo.md`, `docs/frontend/login_admin_gate_historia.md`, `docs/audit-secrets-history.md`.

Formales: `docs/requerimientos/Requerimientos_..._v7.docx` solo dice "Parcial — login con credencial fija", sin defaults: sin cambio. No hay `.tex`. Los `.docx` de `reports/` y `ml_core/reports/` son informes fechados.

## pytest (`api/tests`, `.venv`, con artefactos)
- Antes: 212 passed.
- Después: 220 passed (+8 nuevos), 0 failed.
- Nota: con el Python del sistema (numpy 2) `test_auditoria_api.py` falla en colección (`np.complex_`); usar `.venv`.
