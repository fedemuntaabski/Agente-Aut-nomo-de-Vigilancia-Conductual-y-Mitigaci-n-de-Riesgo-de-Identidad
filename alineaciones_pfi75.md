# Alineaciones PFI75

Rama: `fix/alineaciones-pfi75` (desde `analysis/pruebas-pfi75`, la más reciente no-main). Sin commit ni push.
Etiquetas: **[V]** verificado en esta sesión, **[I]** inferido.

## Hallazgo clave (Tarea 1a) — Redis real ≠ política documentada
Valor leído (GET solo lectura, `scoring:config:acciones`) **[V]**:
`{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar","extremo":"terminar_y_denegar"}`

- Tiene 5 niveles (`extremo`); `scoring:config:umbrales` y `notif_niveles` también (extremo 90–100.0001) **[V]**.
- `alto→terminar_procesos`, o sea el mapeo "viejo", no `alto→alertar` como dice CLAUDE.md **[V]**.
- [I] Parece una configuración de prueba (los tests usan `ACCIONES_5` con `extremo`) o un cambio posterior a la sesión 2026-09-01; no se pudo determinar el origen.
- Decisión del autor ante esta discrepancia: `ACCIONES_DEFAULT` = política documentada (`alto→alertar`), no copia literal de Redis. Redis **no se tocó**; sigue desalineado con el default hasta que alguien lo corrija.

## Tarea 1 — nivel→acción
- `api/app/scoring/config_store.py:149`: `"alto": "terminar_procesos"` → `"alto": "alertar"`. Default ahora: bajo/medio/alto→alertar, critico→terminar_y_denegar (4 niveles, consistente con `UMBRALES_DEFAULT`).
- Docs actualizados: `CLAUDE.md` (bullet "Mapeo nivel→accion_id"), `docs/general/glosario_dominio.md` (entrada `accion_id`), `docs/api/arquitectura_api.md` (refs `:109-114` → `:146-151`, párrafo de mapeo vigente).
- Tests: ningún test depende de `ACCIONES_DEFAULT` (`grep` sin resultados en `api/tests`); `ACCIONES_B`/`ACCIONES_5` son fixtures de PUT, no se tocaron **[V]**.
- Relación con el agente (no tocado): `agent/enforcement.py:64` `NIVEL_TERMINAR_PROCESO="alto"` sigue con `alto→terminar_procesos`. Solo es fallback cuando la API no manda `accion_id`. Ahora API-default ≠ fallback-agente en `alto` (antes coincidían entre sí). `scripts/ensayo_demo_pep.py` calcula `acciones_previstas` con las constantes del agente, no con el default de la API.
- Pendiente: la frase "vigente en Redis" de CLAUDE.md/glosario es hoy falsa respecto del Redis leído (ver hallazgo). No la reescribí porque la decisión es que la política oficial es la documentada; conviene alinear Redis.
- pytest `SCORING_FAKE_REDIS=1 python -m pytest api/tests`: **220 passed, 0 failed, 0 skipped** (18.7 s, con artefactos locales) **[V]**.

## Tarea 2 — dataset
- `docs/data/arquitectura_data.md` §2.2: "sintético… generados proceduralmente" → datos reales hBOX/Huemer Group, fechas, ~50 M eventos, seudonimización, CC BY 4.0, cita Landauer et al. 2022, DOI Zenodo 10.5281/zenodo.7119953, paper IEEE BigData 2022 DOI 10.1109/BigData55660.2022.10020672.
- `CLAUDE.md` (sección "Fuera de alcance", `data/`): "Origen y licencia… no confirmados" reemplazado por lo mismo.
- No tocado: `arquitectura_data.md` obs. 3 ("sin licencia ni atribución explícita para `clue.json`") sigue siendo cierta en cuanto a archivos del repo (no hay `LICENSE`); `dataset_metricas_pfi75.md` §5 (untracked, informe previo) todavía dice "no están en el repo" **[V]**.
- Datos tomados del texto del pedido; no verifiqué DOI/licencia contra Zenodo **[I]**.

## Tarea 3 — `scripts/ensayo_demo_pep.py`
- Causa **[V]**: `base` = hoy a la hora simulada (11 ART = 14:00 UTC) + 45 s·n; al correr antes de las 14:00 UTC los eventos caen >5 min en el futuro → 422.
- Fix: `os.environ.setdefault("SCORING_DISABLE_TIME_WINDOW", "1")` dentro del script (misma técnica que `run_regression_test.py:68`). Timestamps relativos al reloj no sirven porque el ensayo valida la hora simulada. Validación de producción (`schemas.py:42`) intacta.
- Corrida con defaults (11:09 local) **[V]**: 46 eventos, sale sin error y con "se alcanzan 'alto' y 'critico'".
  - Curva: #1 medio (57.9, login), #2–#10 bajo (18.7→37.4), #11–#14 medio (49.5→61.3), **#15 alto** (71.4), #16–#43 alto (78–89.6), **#44 crítico** (90.16) hasta #46 (91.26).
  - Primer bajo #2, medio #1, alto #15, crítico #44; cobertura `parcial`. En aprendizaje hasta #19 (umbral 20).
  - Acciones previstas: alto = terminar demo_exfil; crítico = terminar + denegar carpeta (constantes del agente).
- [I] Al correrlo antes de las 14:00 UTC reproduce el 422 original sin el fix; con hora ≥14:00 UTC los eventos de las primeras horas ya caerían dentro de la ventana.

## Tarea 4 — verificaciones
- (a) `api/app/security/anonymization.py`, `api/app/security/hmac_integrity.py`, `api/security/crypto.py`: **no existen** (`api/app/security` y `api/security` inexistentes) **[V]**. Grep de `anonymization|hmac_integrity|security.crypto|security import` en `*.py`/`*.ipynb`: sin coincidencias, nadie los importa **[V]**. Solo quedan menciones de `HMAC_SECRET_KEY`/`ANONYMIZATION_SALT` en docs (`docs/general/diagnostico_migracion_aws_20260910.md:64`).
- (b) `imblearn`/`imbalanced-learn`: **sin uso** en notebooks ni scripts (grep `*.py`/`*.ipynb`, excluyendo `.venv`). Solo declarado en `README.md:135` y `ml_core/requirements.txt:6` (`imbalanced-learn==0.12.0`) **[V]**.
