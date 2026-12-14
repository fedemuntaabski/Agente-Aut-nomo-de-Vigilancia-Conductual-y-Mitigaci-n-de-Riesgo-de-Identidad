# Fase 1 — Checklist de la entrega y revisión de los videos

Fecha: 14/12/2026. Entrega: 16/12/2026. Rama `entrega/cierre-1612`.

## 1. Checklist de los 6 entregables

| Ítem | Estado | Qué falta | Responsable |
|---|---|---|---|
| Documento final | LaTeX en `C:\Users\User\Documents\GitHub\PFI-Latex` (HEAD `70eae78`, 13/12) con las cifras ya actualizadas; el último PDF compilado está en `PFI-Latex/entrega/` y es del E75 | Aplicar `checklist_revision_documento.md` (Fase 5), compilar y exportar el PDF final | Vos |
| Propuesta inicial | No la encontré en el repo, en el LaTeX ni en Escritorio/Documentos/Descargas (en Descargas hay `01 - Introducción y propuesta.mp4`, que es un video, no el documento) | Ubicar el PDF de la propuesta aprobada y adjuntarlo tal cual | Vos |
| Código generado | Repo en verde (Fase 0: 941 pruebas, regresión con 0 diferencias) | Armar el zip con `git archive` cuando la rama esté cerrada (§1.1) | Yo preparo el comando; vos lo subís |
| Datasets | Datos y artefactos en `data/` (no versionados); hay un problema con los artefactos de la raíz (§1.2) | Armar `entrega_dataset.zip` desde la release vigente (§1.2) y decidir el nivel según el tamaño máximo que acepte la plataforma | Yo armo la lista y el comando; vos elegís el nivel y lo subís |
| Aval explícito del tutor | No hay rastro en el repo | Pedirlo por escrito (mail o nota firmada) y adjuntarlo | Vos |
| Videos | 3 grabados. Solo encontré el guion del video 3 (demo) | Ver los 3 con la lista del §2 y decidir; el video 3 tiene una frase engañosa (§2.1) | Vos (mirarlos); yo dejé la comparación |

### 1.1 Código generado: qué se entrega

El Anexo H dice "código fuente … sin historial de versiones". Se arma desde la rama final, así que entran solo archivos versionados:

```bash
git archive --format=zip --prefix=UMBRAL/ -o UMBRAL_codigo.zip entrega/cierre-1612
```

Contenido (747 archivos versionados): `agent/`, `api/`, `frontend/` (sin `node_modules/` ni `dist/`), `scripts/` (notebooks `Fase1`–`Fase6` y `Auditoria1`–`4` incluidos), `infra/`, `iam_keycloak/`, `docker_config/`, `models/score_hibrido/config_score_hibrido.json` e `iso_calibracion.json`, `demo/`, `docs/`, `reports/`, `research_notes/`, `capturas_e75/`, `.github/workflows/ci.yml`, `README.md`, `DATASETS.md`, `DEMO.md`, `.env.example`, `api/.env.example`, `frontend/.env.example`, `frontend/.env.aws` (sin secretos, solo `VITE_API_URL=/api`), `infra/secrets.tf` (solo nombres y descripciones de los secretos, sin valores).

Lo que **no** debe entregarse (verificado: ninguno está versionado, así que `git archive` ya los deja afuera):

- `.env`, `api/.env`, `frontend/.env` (credenciales de Supabase, Upstash, SMTP y contraseñas del panel).
- `.venv/`, `frontend/node_modules/`, `frontend/dist/`, `frontend/coverage/`, `htmlcov/`, `.coverage`, `.pytest_cache/`, `__pycache__/`.
- `api_run_20260901.log`, `alternativas_proximo_goal.md`, `docs/evaluacion_comparticion_20261209/09_proximo_goal.md`.
- `_backup_clue_combinado_*`, `artifacts_v2/` (1,5 GB), `data/` entero (va en el paquete de datos), `reports/` no versionados.
- `demo/registros/`, `.claude/`, estado de Terraform y keys de agente.

Datos personales **versionados** que sí saldrían en el zip: dos casillas de Gmail en `demo/README.md:49` y `demo/ensayos.md:44`. Se reemplazan por "la casilla del administrador" en la Fase 4.

### 1.2 Datasets: qué se entrega

- **CLUE-LDS original (14 GB): no se sube.** Se cita el DOI 10.5281/zenodo.7119953 (CC BY 4.0), como dicen el Anexo H y `DATASETS.md`.
- **OpTC, HEIAuthRisk, IAM-UEBA: no se redistribuyen.** Enlace en `DATASETS.md` (OpTC ya está; conviene sumar las otras dos en la Fase 4).
- **Problema de los artefactos de la raíz.** Comparé con `sha256sum -c` los artefactos de la raíz contra `data/sandbox/20261207/aws/release/SHA256SUMS`, que es la release vigente. 9 de 13 coinciden y 4 no:
  - `scripts/models/isolation_forest.joblib` (el de la raíz es el IF con país);
  - `models/score_hibrido/iso_train_reference.pkl`;
  - `scripts/models/isoforest_test_results.parquet`;
  - `models/score_hibrido/config_score_hibrido.json`, que es lo esperado: la versionada lleva `puerta_linea_base` y **es la que va**.

  Si el zip se arma desde la raíz, el sistema entregado no es el evaluado. **El paquete se arma con los artefactos de `data/sandbox/20261207/aws/release/`, menos su `config_score_hibrido.json`.** Las corridas de la Fase 0 se hicieron con los artefactos de la raíz; la regresión compara la API contra la simulación fuera de línea con los mismos artefactos, así que el 0 vale igual.

`entrega_dataset.zip` (el nombre que cita `README.md`, se descomprime en la raíz), en tres niveles según lo que acepte la plataforma:

| Nivel | Contenido (rutas relativas a la raíz) | Tamaño aprox. | Qué permite |
|---|---|---|---|
| A. Mínimo | Release: `scripts/models/*` (6), `models/score_hibrido/iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl`, `iso_calibracion.json`, `data/feature/scaler_isoforest.pkl`, `scaler_lstm.pkl`, `type_encoding.pkl`; partición `data/benchmark/ampliado/manifest.json` y `base/manifest.json`; un `SHA256SUMS` | ~5 MB | Correr la API, el agente, la demo y las pruebas que piden artefactos |
| B. Recomendado | A + `data/feature/isoforest_features.parquet` (1 MB) + `data/processed/score_hibrido/` (11 MB) + `reports/score_hibrido/regresion_fase7/` (199 MB, los eventos de la regresión) | ~215 MB | A + reproducir la regresión del puntaje |
| C. Completo | B + `data/processed/clean_*.parquet` (1,1 GB: eventos limpios por usuario) + `data/feature/lstm_sequences.npy` y `sequence_uid_map.pkl` (520 MB) | ~1,8 GB | B + reentrenar y rehacer el benchmark sin bajar CLUE-LDS |

Recomendación: **B**, y C solo si la plataforma lo acepta. Si no entra ni B, A más el enlace a CLUE-LDS y los notebooks `Fase1`–`Fase6`, que regeneran el resto.

## 2. Videos

Herramientas: no hay `ffmpeg` ni un transcriptor en esta máquina, así que **no pude ver ni escuchar los videos**. El video 3 se compara con su guion (`demo/guion_demo.md`, `demo/PASO_A_PASO.md`, `demo/README.md`), con el código actual y con el ensayo de la demo en modo de prueba de la Fase 0.

Criterio: **falso/engañoso** (contradice cómo funciona el sistema o lo que afirma el documento); **desactualizado** (era cierto al grabar y hoy cambió un detalle, sin inducir a error); **cosmético**.

### 2.1 Video 3 (demo)

Fecha de grabación probable: después del 16/11. `demo/README.md` cita la release `20261116-103416-4e85d1d` (commit `baf6d06`, 16/11), que es la primera con IF sin país, novedad informativa y regla de ubicación. En `C:\Users\User\Videos\` hay grabaciones de OBS del 17/11 y del 19/11. **Confirmalo vos.**

| Momento del guion | Qué dice o muestra | Qué hace el sistema hoy | Clase |
|---|---|---|---|
| 1:40 | «Mismo día, dos países, una carpeta nueva y un volumen de archivos que no tiene nada que ver con su rutina: crítico.» | El crítico lo fija **solo la regla de ubicación** (país conocido no usado en 90 días). La carpeta nueva es novedad de recurso, **informativa**: no cambia ni puntaje ni nivel. El volumen solo lleva a alto o medio: en el ensayo de la Fase 0, el nivel es alto hasta el evento 40 (puntaje ~77-81) y pasa a crítico en el primer evento desde RU con 86,80, que está debajo del umbral 90 | **Engañoso.** Presenta la carpeta nueva y el volumen como causas del crítico, justo lo contrario de "novedad solo informativa" y "el país va por la regla de ubicación" |
| 3:05 | «Señales que se desviaron»: «dos países en el mismo día … y una mezcla de actividad que no es la suya» | Desde la release del 16/11 la explicación omite `n_distinct_countries` porque el IF sin país no la usa (`explainability.py:37`, `columnas_usadas`, mismo commit `ea07d4b`). El país aparece en el **motivo** (regla de ubicación), no entre las señales del modelo | Si el video se grabó con la release del 16/11: la pantalla no muestra el país como señal, pero **la narración atribuye el país a las "señales que se salieron de lo normal" → engañoso leve**. Si se grabó con una release anterior y la pantalla muestra "países distintos" como señal del modelo → **engañoso** |
| 1:40 / notas | Puntaje "~90-94" en el crítico | Con la release actual el crítico puede verse con un puntaje menor a 90 (86,80 en el ensayo): el nivel lo fija la regla, no el puntaje | Desactualizado (no se narra el número) |
| Encabezado | Crítico a los 34-40 s; acción a los 46-49 s | Última medición en la instancia: crítico a 33,8 s; confirmación a 44,3 s | Desactualizado |
| 3:30 | «primer acceso a Sueldos 2026, una carpeta que Lucía nunca había tocado» | Correcto: es la novedad de recurso, presentada como dato del evento. En la explicación, el primer acceso del evento no lleva la etiqueta "(informativo)" y los adicionales sí (`hybrid_service.py:474-480`) | Correcto; inconsistencia cosmética en la UI |
| 2:15 | Keycloak cierra la sesión y pide segundo factor | Respaldado: `iam_providers.py` cierra la sesión y marca el riesgo; el flujo del realm exige OTP | Correcto |
| 2:30 | Correo «[UEBA] lucia.fernandez nivel=critico…» | Respaldado: `notifications.py:395`; correo solo en crítico (`preparar_estado.ps1`) | Correcto |
| Todo el video | No menciona D1 (puerta de línea base) ni 3d (detector de exposición), agregados el 07/12 | En la demo con VPN el nivel lo sigue fijando la regla de ubicación; D1 va antes y no baja un crítico de esa regla | Desactualizado, no incorrecto |
| Notas para los narradores | «No decir "regla de piso"» | Correcto: en el camino por defecto la regla de piso ya no incluye la novedad | — |

**Recomendación para el video 3:** no hace falta regrabar la demo. Hay que **corregir la frase de 1:40** (y la de 3:05 si se dijo así). La opción más barata es volver a grabar solo la voz de esos dos tramos (unos 15 s cada uno) sobre la misma imagen. Texto sugerido:

- 1:40: «Ahí está: la sesión de Lucía aparece desde un país que nunca usó, y eso solo ya la lleva a crítico. La carpeta nueva y el volumen quedan registrados como contexto para el analista.»
- 3:05: «Estas son las señales del modelo que se salieron de lo normal, y arriba el motivo del crítico: un país nuevo para Lucía.»

Si no hay tiempo de editar, la alternativa mínima es un cartel en pantalla en esos dos tramos con la misma aclaración.

### 2.2 Videos 1 y 2 (presentación): sin guion

No encontré sus guiones en el repo, en el historial de git ni en el repo del LaTeX. Archivos candidatos: `C:\Users\User\Videos\Videos\Video1.mp4` y `Video2.mp4` (26/10/2026), y `C:\Users\User\Downloads\01 - Introducción y propuesta.mp4` (10/11). **Si son los del 26/10, se grabaron antes del cambio del 16/11** (IF sin país y novedad informativa): es muy probable que tengan afirmaciones hoy falsas.

Lista para revisar mientras los mirás. Cada fila es falsa o engañosa si aparece:

| # | Qué buscar | Valor correcto hoy | Clase si aparece el valor viejo |
|---|---|---|---|
| a | Que Isolation Forest usa el país, o que el país "suma riesgo" en el modelo | El país se evalúa aparte, con la regla de ubicación (crítico si es un país conocido que el usuario no usó en 90 días) | Engañoso |
| b | Que un recurso nuevo (carpeta, proceso o destino) sube el nivel o dispara una alerta | La novedad de recurso es informativa: va a la explicación y no cambia ni puntaje ni nivel | Engañoso |
| c | "Regla de piso" que eleva a alto cuando los recursos nuevos superan el cuantil poblacional | En el camino por defecto la novedad no participa de la regla de piso | Engañoso |
| d | LSTM o Markov como parte del sistema que decide | Son caminos alternativos; el camino por defecto es IF sin país + regla de ubicación + novedad informativa + D1 + 3d | Engañoso |
| e | Tasa de falsos positivos en alto: 2,66 %, 1,81 %, 5,37 % o 5,59 % como valor actual | 1,06 % en DEV (p90 semanal 2,13 %) | Falso si se presenta como actual |
| f | Latencia: 13,5 ms y 3,1 s | 13,33 ms (cómputo) y 2,8 s (nube, p95) | Desactualizado |
| g | Pruebas: 801, o 35 del frontend con 34,9 % | 941; frontend 112 con 98,3 % de líneas | Desactualizado |
| h | Precisión "14 de 111" o "etiquetado provisional / sin analista" | 13 de 65 (20,0 %), contra el juicio de una analista | Falso en lo del analista |
| i | "Ninguna mejora se promovió" | D1, D5 y 3d están en el camino por defecto | Falso |
| j | Proveedor IAM "simulado" | Hay Keycloak y Microsoft Entra ID | Desactualizado |
| k | "La integración continua no corre" | Los 4 trabajos de la CI pasan | Falso |
| l | "Sin límite de intentos de inicio de sesión" | 10 fallos por usuario y bloqueo de 900 s | Falso |

Recomendación: si aparece a, b, c, d, h, i, k o l, regrabá ese tramo o agregá un cartel; si solo aparecen e, f, g o j como "en ese momento", alcanza con un cartel "cifras al 26/10/2026; valores finales en el documento".
