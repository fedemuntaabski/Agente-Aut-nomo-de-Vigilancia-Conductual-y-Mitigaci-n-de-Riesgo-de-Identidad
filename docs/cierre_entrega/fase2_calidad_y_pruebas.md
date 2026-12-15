# Fase 2 — Calidad, bugs y pruebas del frontend

Fecha: 14/12/2026. Rama `entrega/cierre-1612`. Cambios sin commitear.

## 1. Cómo se revisó

- Frontend: `oxlint` y `tsc -b` sin errores ni avisos, antes y después de los cambios. El build solo avisa que un bloque pesa más de 500 kB (recharts); no es un error.
- Python (`agent/`, `api/app/`): no hay `ruff`, `pyflakes` ni `vulture` en `.venv` y no los instalé. La revisión fue con búsquedas dirigidas:
  - `requests` sin `timeout`: ninguno. Los 7 llamados a Keycloak, Entra y Gemini lo tienen, a veces en la línea siguiente.
  - `except Exception` (29 casos): todos registran el error con `logger.exception` y son de mejor esfuerzo a propósito (persistencia en Postgres, auditoría, IAM, scheduler). Ninguno traga el error en silencio.
  - Secretos escritos en el código: ninguno. `.env`, `api/.env` y `frontend/.env` no están versionados; `infra/secrets.tf` solo tiene nombres y descripciones.
  - `console.log`, `any`, `@ts-ignore`: ninguno. Hay un solo `eslint-disable` justificado (`IamProvidersForm.tsx:34`, dependencias de un efecto).
  - TODO/FIXME: ninguno pendiente.
- Agente ante errores de red (`agent/api_client.py`): ya reintenta ante caídas de conexión, timeouts y 5xx, con espera creciente y variación aleatoria. Distingue 401/403 (circuit breaker) de los rechazos definitivos (400/422) y guarda en buffer lo que no pudo enviar. No hace falta cambiarlo.

## 2. Hallazgos y cambios

| # | Archivo | Problema | Cambio | Riesgo | Cómo se valida | Estado |
|---|---|---|---|---|---|---|
| 1 | `frontend/src/components/ThresholdsForm.tsx:39-40` | Al corregir "Crítico desde" con un valor inválido, el mensaje decía «menor que 100.0001»: mostraba el valor interno con el que se guarda el techo del último nivel | Si el techo supera 100, el mensaje dice «como máximo 100» | Bajo: solo cambia el texto; la validación es la misma | Prueba `rechaza un valor vacio y uno por encima del techo` (exige el texto nuevo y que no aparezca `100.0001`) | Hecho |
| 2 | `docs/contexto/testing.md` | Decía «35 pruebas en 5 archivos» y «34,92 %» en el frontend, y cifras del 16/11 en la API | Cifras del 14/12: API 596 (+1 omitida) y 95,55 %; agente 93,71 %; frontend 128 pruebas y 99,28 % de líneas; piso de cobertura | Nulo (documentación) | Comparación con `cifras_validacion.md` | Hecho |
| 3 | `frontend/vite.config.ts` | Sin piso de cobertura: el CI del frontend no detectaba si la cobertura bajaba | `coverage.thresholds`: líneas, sentencias y funciones 95 %, ramas 90 % | Bajo: si alguien borra pruebas, `npm test` falla (es la intención) | `npm test` pasa con el piso puesto (exit 0) | Hecho |
| 4 | `.env` de la raíz (local, no versionado) | Al cargar la API, dotenv avisa `could not parse statement` en 10 líneas: son encabezados `===…` y textos sin `#` | Ninguno: es tu archivo de credenciales. Si querés que no aparezcan los avisos, poné `#` delante de esas 10 líneas (1, 7, 8, 11, 15, 21, 26, 30, 33 y 34) | — | — | Para vos |
| 5 | `scripts/run_regression_test.py:4` | El docstring dice «camino por defecto (IF + novedad)» | No se tocó: es un comentario del script de regresión, que no hay que modificar antes de la entrega | — | — | Descartado (ver §4) |

Los hallazgos de la vista «Por qué pasó esto» (no muestra la regla de ubicación, textos de la versión 1, novedad presentada como desvío) son mejoras visibles y están en `fase3_mejoras.md`.

## 3. Pruebas del frontend

Meta fijada para estos dos días: **ramas ≥ 93 %** y un piso de cobertura en el CI. Las líneas ya estaban en 98,3 %, así que el margen estaba en las ramas de error y de borde que la demo no recorre.

| | Antes (Fase 0) | Después |
|---|---|---|
| Archivos de prueba | 13 | 15 |
| Pruebas | 112 | **128** |
| Líneas | 98,3 % (929/945) | **99,28 %** (968/975) |
| Sentencias | 97,11 % | 98,1 % |
| Ramas | 90,54 % (737/814) | **93,55 %** (784/838) |
| Funciones | 98,23 % | 99,13 % |

Pruebas agregadas:

- `ThresholdsForm.test.tsx` (+6):
  - un "hasta" válido mueve el "desde" de arriba;
  - "hasta" que pisa el techo;
  - Enter aplica y Escape descarta;
  - último nivel fijo en 100 y primer nivel no editable;
  - solo lectura;
  - "Guardando…" mientras espera la API.
- `tarjetas.test.tsx` (nuevo, 5): `ThemeToggle` (alterna y recuerda el modo) y `UserScoreCard` (motivo, explicación, IAM, confirmación con y sin estado o fecha, puntaje nulo).
- `motivo.test.ts` (nuevo, 4): traducción de las reglas del `motivo` y redacción de la novedad de recurso (Fase 3).
- `usuario.test.tsx` (+1): crítico por regla de ubicación con novedad, en la vista «Por qué pasó esto» (Fase 3).

## 4. Descartado por riesgo

- **Cambios en `api/` o `agent/`**: no encontré fallas reales. Los únicos candidatos eran comentarios viejos en el motor de puntaje y en el script de regresión; tocarlos obliga a volver a correr la regresión (~26-37 min) sin ningún beneficio funcional.
- **Etiqueta "(informativo)" en la primera novedad que devuelve la API** (`hybrid_service.py:474`): es un cambio de texto en el motor de puntaje. Se resolvió del lado del frontend (Fase 3) para no tocar la API.
- **Dividir el bundle de más de 500 kB** (aviso del build): cambia cómo se cargan las páginas; no aporta a la entrega y puede romper la navegación.
- **`npm audit fix`**: actualiza dependencias y cambia el `package-lock.json`; queda para después de la defensa.

## 5. Validación

| Validación | Resultado |
|---|---|
| `npm run lint` | sin errores |
| `tsc -b` | sin errores |
| `npm test` | 15 archivos, 128 pruebas aprobadas, piso de cobertura cumplido |
| `npm run build` | correcto |
| pytest API y agente, regresión, demo en dry-run | No se volvieron a correr: esta fase no cambió ningún archivo Python ni artefacto. Resultados vigentes: los de la Fase 0 (596 + 233 aprobadas, 0 diferencias, ciclo de la demo completo) |
