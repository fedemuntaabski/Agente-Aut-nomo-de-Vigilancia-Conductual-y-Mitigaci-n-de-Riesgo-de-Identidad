# Devolución para el LaTeX: tareas T1–T8 de la devolución del 90 % (16/11)

Responde a `correcciones_devolucion_90_codigo.md`; las tareas Lx refieren al checklist de `correcciones_devolucion_90_latex.md` (§11). Rama `entrega/limpieza`. El detalle de cada tarea está en `docs/devolucion_90/` (`plan.md` tiene los criterios, fijados antes de medir). Las cifras son del 16/11.

## Cambios que afectan al texto en todos los capítulos

**Cambió el camino por defecto.** Ahora es IsolationForest sin la variable de país, más una regla explícita de ubicación, más la novedad de recurso solo informativa. Es el resultado de T4b y T4c, medido con el gate y una sola vez en HOLDOUT. Toda mención del default (cap. 8, 9 y 10, `tab:efecto-default`) tiene que decir esto:

> El camino por defecto puntúa con IsolationForest sobre el agregado usuario-día (7 variables efectivas: el país se retiró del modelo) con calibración por historia y decaimiento. Una regla explícita de ubicación fija el nivel mínimo en crítico cuando el usuario aparece en un país que no usó en los últimos 90 días (si ya tiene historia o tenía otro país conocido). La detección de novedad de recurso se informa en la explicación, pero no eleva el nivel.

| Métrica (CLUE, días reales) | Antes (15/11) | Ahora |
|---|---|---|
| FPR ≥ alto, DEV | 2,66 % | **1,81 %** |
| p90 semanal, DEV | 4,95 % | 5,19 % |
| FPR crítico, DEV | 0,08 % | 0,10 % |
| Alertas en DEV (6.132 días) | 163 (58 de solo novedad) | 111 (0 de solo novedad) |
| Alertas que merecían revisión, con alerta | 14 de 14 | 14 de 14 |
| FPR ≥ alto, HOLDOUT (una corrida, 5.912 días) | no medido para el default | **1,05 %** (p90 2,48 %, crítico 0,03 %) |

Con el default nuevo, la precisión provisional frente al juicio de revisión queda en 14 de 111 = 12,6 %. Se calcula sobre las mismas etiquetas, y las alertas nuevas del modelo sin país (8 días) no están etiquetadas, así que conviene citarla con esa salvedad o no citarla.

---

## L8 · T1. Regresión del puntaje (`pruebas.tex:417, 441`, fila 9 de `tab:cumplimiento-objetivos`)

**Causa de las 6 diferencias de antes.** El oráculo de Fase 6 estaba mal, no la API: los 24 eventos del usuario estaban duplicados en los archivos procesados (27 `id` repetidos entre `clean_valid_*`), y además el oráculo era del 02/09. Con los eventos sin duplicar, el cálculo fuera de línea coincide al dígito con la API.

**Cambio.** La regresión compara ahora la API contra la simulación fuera de línea del mismo camino, la que da las métricas del benchmark. Hay una variante por camino, se reproducen 3 usuarios reales intercalados por tiempo y se compara cada usuario-día.

| | Camino por defecto (`iso`) | v1 (`lstm`) |
|---|---|---|
| Usuarios / eventos / usuario-días | 3 / 67.066 / 1.923 | 3 / 67.066 / 1.923 |
| Tolerancia (fijada antes) | 0 diferencias de nivel, \|Δ\| ≤ 0,5 | 0 de nivel, \|Δ\| ≤ 0,05 |
| Resultado | **0 diferencias, Δ máx. 0,0** | **0 diferencias, Δ máx. 0,0** |
| Dónde corre | local (22 min; necesita artefactos no versionados) | local (23 min) |

Texto propuesto para `pruebas.tex:441` (reemplaza "limitación conocida y no prueba superada"):

> La regresión del puntaje reproduce por `POST /eventos` el historial real de tres usuarios (67.066 eventos, 1.923 usuario-días) y compara, por día cerrado, el puntaje y el nivel contra la simulación fuera de línea del mismo camino. En el camino por defecto no hay diferencias (Δ máximo 0,0, tolerancia 0,5 y ninguna diferencia de nivel); en la versión 1 tampoco (Δ máximo 0,0, tolerancia 0,05). Corre en local porque necesita los artefactos de modelo, que no están versionados. Las diferencias de la versión anterior venían del oráculo: eventos duplicados en los datos procesados y un oráculo generado con otros artefactos.

## L9 · T2. Pruebas del frontend (`pruebas.tex:443`, `tab:inventario-pruebas`, `tab:ejecucion-pruebas`, `tab:cobertura-codigo`, totales "748")

- vitest con Testing Library (jsdom): **35 pruebas en 5 archivos**.
  - `client.ts`: token, 401, `ApiError` y zod.
  - Esquemas zod contra respuestas reales de la API.
  - Badges de nivel y cobertura, y el progreso de aprendizaje.
  - Formulario de umbrales: no crecientes, vacíos, fuera de rango, y que no llame a `onSave`.
  - Guardia de sesión de `App.tsx`.
- **Cobertura de líneas: 34,92 %** (330 de 945; 33,08 % de sentencias). No se fija meta de 85 %: el objetivo 9 se mide en la API y el agente.
- Se agregó `npm test` al job `frontend` del CI, con la cobertura como artifact. Mientras el CI no corra (T6), es verificación local.

Texto para `pruebas.tex:443`: "El panel tiene una suite propia de 35 pruebas (vitest y Testing Library) sobre el cliente HTTP, los esquemas de respuesta, los indicadores de nivel y cobertura, la validación de umbrales y la guardia de sesión; cubre el 34,9 % de las líneas del frontend."

**Totales** (reemplazan "748", `pruebas.tex:56, 147, 456`, `conclusiones.tex:32`):

| Suite | Pruebas | Archivos |
|---|---|---|
| API | 557 | 55 |
| Agente | 203 | 17 |
| Frontend | 35 | 5 |
| **Total** | **795** | **77** |

## L10 · T3. `icacls` real (`pruebas.tex:444`, fila 4 de `tab:cumplimiento-objetivos`)

`agent/tests/test_enforcement_icacls_real.py` tiene 3 pruebas que solo corren en Windows. Sobre una carpeta temporal:
- deniega de verdad con el `Enforcer`;
- comprueba que el acceso falla;
- revierte;
- compara la ACL contra la previa (`icacls /save` antes y después, byte a byte).

Cubren los dos caminos de reversión. Pasan en esta PC, no elevada.

**Hallazgo:** sin elevación, `icacls /restore` sale con 1300 (`ERROR_NOT_ALL_ASSIGNED`, falta `SeRestorePrivilege`) y el agente cae en el respaldo `/remove:d`. La ACL queda idéntica igual, porque no había denegaciones previas del usuario. El `/restore` exacto exige un proceso elevado, como el runner de CI.

Texto para `pruebas.tex:444`: "Las pruebas de mitigación incluyen una ejecución con `icacls` real sobre una carpeta temporal, que verifica la denegación efectiva y que la ACL vuelve a ser idéntica a la previa; sin privilegios de restauración, la reversión usa `/remove:d`."

## L10 · T6. CI (`10.2.3`, "en verde" del cap. 10)

**Sigue sin correr.** Un workflow mínimo (`hello.yml`, un solo `echo`, sin actions) también termina en `startup_failure` con `path: BuildFailed` y 0 jobs (corrida 43868561491). Eso descarta el YAML, las actions y las políticas; no hay organización y la cuota de minutos de noviembre está casi intacta.

La causa está del lado de la cuenta o del repo en GitHub (`docs/devolucion_90/t6_ci.md`), así que la memoria **no puede decir "en verde"**. Texto: "El CI está definido (`ci.yml`, cuatro jobs: frontend, API, agente en Windows e infraestructura) pero desde el 08/11 GitHub no inicia las corridas, ni siquiera de un workflow mínimo; la suite se verificó en local con la misma configuración."

## L5 · T5. Datasets y perfilado (`2.2.4`, `datos.tex:179`)

- Tabla consolidada con fuentes en `docs/data/relevamiento_datasets.md`: 14 datasets o familias, con Origen, Dominio, Etiquetas, Ubicación, Acceso/licencia, Decisión y Fuente. Incluye CERT r4.2–r6.2, descartado por sintético (Glasser y Lindauer, 2013).
- Perfilado (`reports/perfilado_clue/perfilado.md`, 50.522.931 eventos):
  - `location.countryCode` falta en el **99,76 %** de los eventos crudos y en el **99,95 %** de la población de entrenamiento (`clean_valid`);
  - `role` falta en el 87,8 % e `isLocalIP` en el 99,5 %;
  - 49 tipos de evento, 5.389 uid y 52 países.

Texto para `datos.tex:179`: "Un perfilado de completitud de los 50,5 millones de eventos muestra que el país falta en el 99,76 % (99,95 % en la población de entrenamiento); ese análisis, hecho antes, habría anticipado que la variable de país funcionaría como un interruptor."

## L13 y L14 · T4. Qué se cambió primero (§9.3, 9.2.2, 8.3.1, 8.3.4, `tab:efecto-default`, `tab:limitaciones-producto`)

Lo que se cambió, en orden:

1. **Novedad informativa (T4b).** Se midieron 5 opciones con un criterio fijado antes de medir:

   | Opción | FPR ≥ alto | Alertas |
   |---|---|---|
   | Vigente | 2,66 % | 163 |
   | No contar lo creado por el usuario | 2,89 % | 177 |
   | Solo carpetas preexistentes | 3,05 % | 187 |
   | FPR del cuantil 0,01 | 2,04 % | 125 |
   | **Informativa** | **1,71 %** | **105** |

   Ninguna pierde alertas que merecían revisión. Las opciones 1 y 2 empeoran porque el umbral es un cuantil poblacional: al sacar ruido del numerador, también baja el umbral.
2. **País fuera del modelo y regla explícita (T4c).** El IF se reentrenó con la variable constante en train, así que los árboles no la usan. El país ahora actúa por una regla configurable (`SCORING_PAIS_NUEVO_NIVEL`, default crítico) que aparece en la explicación y el motivo. FPR 1,81 %, que pasa el gate. En la demo, el crítico con VPN viene de la regla y se lee en el panel: "Nivel mínimo crítico por ubicación nueva (RU)". Sin la regla, la exfiltración sola llega a medio (~57).
3. **HOLDOUT (T4f):** 1,05 % de FPR ≥ alto, por debajo de DEV, así que no hay sobreajuste visible. La corrida es de la regla antes de una enmienda (cambio de país sin historia) que en DEV no cambió nada.

Para `tab:limitaciones-producto`, fila "El país actúa como interruptor": pasa a **resuelta**. "El país salió del modelo; ahora actúa por una regla explícita, configurable y explicada."

**Aviso de sobreajuste (para §9.3):** la elección de T4b usó las etiquetas de DEV. HOLDOUT lo mitiga, pero no lo elimina.

**Pendiente o trabajo futuro:**
- **T4a, etiquetado:** sigue **provisional**. La planilla del analista no volvió; mantener "provisional" en §8.5 y §9.1.
- **T4d, compartición externa:** trabajo futuro. La hipótesis se apoya en 5 casos.
- **T4e, piloto de host:** protocolo escrito en `docs/devolucion_90/t4ade_etiquetado_y_piloto.md`, para citarlo como primer paso del trabajo futuro: 5 equipos, 6 semanas, `--dry-run`, consentimiento según Ley 25.326 (arts. 4, 5, 9, 14 y 16) y LCT (arts. 65, 70 y 71), bitácora firmada de acciones reales.

## L8, L9 y L16 · T7. Cifras del cap. 10 (10.2.1, 10.2.4, 10.4.1 y 10.4.3)

- **Pruebas omitidas en la configuración de CI**: 33 en una copia limpia, sin artefactos ni `.env`. Hay 515 aprobadas y ninguna fallida con los 4 archivos que el CI ignora.

  | Motivo de la omisión | Pruebas |
  |---|---|
  | Faltan artefactos de modelo | 28 (14 + 10 + 4) |
  | Faltan `artifacts_v2/` o datos procesados (v2) | 3 |
  | Falta la referencia Markov de sandbox | 2 |

  Reemplaza "25 + 3 + 2 = 30": las 3 nuevas son de la regla de ubicación.
- **Cobertura con artefactos** (`scripts/cobertura_local.ps1`, 16/11):

  | Componente | Archivos de código | Sentencias | Líneas | Combinado |
  |---|---|---|---|---|
  | API | 30 | 3.332 | 95,35 % | 94,10 % |
  | Agente | 8 | 1.124 | 92,97 % | 92,32 % |
  | **Total** | — | **4.456** | **94,75 %** | — |

  Reemplaza 2.808 / 1.107 / 3.915. Los "44 y 15" del inventario eran archivos de prueba: hoy son 55 y 17.
- **Latencia local (RNF-01)**, camino por defecto, 16/11 (`scripts/evidencia/bench_rnf01_resultado_iso_20261116.json`): p95 **13,51 ms**, media 12,75 ms, p50 12,57 ms y p99 15,61 ms. Son 1.000 eventos sin errores por HTTP real a 127.0.0.1, con Redis en memoria y sin Postgres. Es la medición vigente: reemplaza tanto el 13,4 como el 13,71 ms, que eran de la configuración anterior.
- **Despliegue (16/11):** release `20261116-103416-4e85d1d`, commit `4e85d1d`, con el default nuevo. Se desplegó con `empaquetar_api.ps1` y `desplegar_api.ps1` sobre la EC2 `i-0b2a6179e41985b60` (us-east-2), que se prendió para esto y se apagó al terminar (`apagar.ps1`, `stopped` confirmado).
  - **SHA-256** de los artefactos en la instancia, iguales a los locales: `isolation_forest.joblib` `18dd0620…`, `iso_calibracion.json` `0e1ca0f9…`, `iso_train_reference.pkl` `6c92437f…`, `scaler_isoforest.pkl` `63169851…`, `config_score_hibrido.json` `ddd6e60e…`.
  - **TLS:** Let's Encrypt (YE2), vence el 04/01/2027; HSTS `max-age=31536000`; HTTP → HTTPS con 308.
  - **Códigos HTTP:** `/` 200; `/api/health` 200 (artefactos cargados, Redis real y Postgres OK); `/api/health/ready` 200; `/api/usuarios` sin credencial 401; `/api/docs` 404 (deshabilitado).
  - **Punta a punta:** evento con la key de agente individual en modo estricto, nivel medio y acción `alertar`, en 5,95 s (`demo/verificar.ps1`).
  - No se corrió el proceso del agente contra la EC2. Habría cambiado el estado de Lucía, que quedó en crítico por la última toma; resetearlo es parte del runbook de la demo (`demo/reset_toma.ps1`), no de esta verificación.

## L7 · T8. Metodología

Tabla de incrementos con inicio, fin, alcance, release y ajustes, cada uno con su commit: `docs/devolucion_90/t8_metodologia.md`. Herramienta de seguimiento: **solo git**, con ramas por funcionalidad y documentos de sesión; no se usaron Issues ni tableros.

## Corrida final (16/11, configuración definitiva, commit `888af64` y siguientes)

| Verificación | Resultado |
|---|---|
| Suite de la API, con artefactos | 557 aprobadas |
| Suite del agente (Windows) | 203 aprobadas |
| Suite del frontend | 35 aprobadas |
| Regresión `iso` / `lstm` | 0 diferencias en las dos (1.923 usuario-días cada una) |
| Latencia local p95 | 13,51 ms |
| Release en la EC2 | `20261116-103416-4e85d1d`, verificada y apagada |
| CI en GitHub | sin correr (`startup_failure` de cuenta o repo, pendiente del autor) |

**Pendientes del autor:**
1. Reactivar Actions o seguir el caso con soporte (`t6_ci.md`).
2. Confirmar el etiquetado con el analista, si vuelve la planilla.
3. Antes de grabar, `demo/reset_toma.ps1`: Lucía quedó en crítico por la última toma.
4. Volver a ensayar la demo con la release nueva: el crítico ahora sale de la regla de ubicación. Los ensayos de `demo/ensayos.md` son de la release anterior.
