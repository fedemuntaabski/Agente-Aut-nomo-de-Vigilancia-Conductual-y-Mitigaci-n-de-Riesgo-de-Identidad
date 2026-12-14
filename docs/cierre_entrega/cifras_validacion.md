# Cifras de validación por fase

Rama `entrega/cierre-1612`, creada desde `origin/evaluacion/comparticion` (`04755c7`), sin upstream.

Entorno de todas las corridas (sin efectos reales): `SCORING_FAKE_REDIS=1`, `SUPABASE_DB_URL`, `SMTP_HOST`, `GEMINI_API_KEY`, `SCORING_API_KEY` y `SCORING_ADMIN_KEY` vacías. Python de `.venv`, Node 24.18.0.

## Fase 0 — línea base (código sin cambios, 14/12/2026)

| Validación | Resultado |
|---|---|
| API (`cd api; pytest`) | 596 aprobadas, 1 omitida, 0 fallidas (49 s) |
| Agente (`pytest agent/tests`) | 233 aprobadas, 0 fallidas (3 s) |
| Total de pruebas automatizadas | 596 + 233 + 112 = **941** |
| Frontend `npm run lint` (oxlint) | sin errores |
| Frontend `tsc -b` | sin errores |
| Frontend `npm run build` | correcto; aviso de tamaño: un chunk supera 500 kB |
| Frontend `npm test` | 13 archivos, **112 pruebas** aprobadas |
| Cobertura del frontend | líneas **98,3 %** (929/945) · sentencias 97,11 % · ramas 90,54 % (737/814) · funciones 98,23 % |
| Regresión del puntaje (`run_regression_test.py`, camino `iso`) | **OK: 0 diferencias de nivel**, máx. \|Δ\| 0,0 (tolerancia 0,5); 67.066 eventos, 1.923 usuario-días, 3 usuarios; 2.245 s (~37 min, más que los 1.572 s anteriores porque corrió en paralelo con las suites). El log muestra `RuntimeError: SUPABASE_DB_URL no configurada`: es la señal esperada de que no se escribió en Postgres |
| Demo en dry-run (`ensayo_demo_pep.py`) | ciclo PDP→PEP cerrado; 46 eventos; primer `alto` en el evento 15; primer `critico` en el evento 41 (primer evento desde RU, puntaje 86,80: el crítico lo fija la regla de ubicación, no el puntaje); acción `terminar_y_denegar`, 6 confirmaciones del agente |

Observaciones:

- Las corridas usan los artefactos de la raíz del checkout. 4 de ellos no son los de la release vigente, entre ellos el IF, que en la raíz es la versión con país (ver `fase1_checklist_entrega_y_videos.md` §1.2). La regresión vale igual, porque compara la API contra la simulación fuera de línea con los mismos artefactos. El puntaje del ensayo de la demo, en cambio, no es el de la release vigente: el nivel crítico sí, porque lo fija la regla de ubicación.

- Antes de correr hubo que hacer `npm ci`: `frontend/node_modules` estaba incompleto (faltaba `@testing-library/*`) y las 13 suites fallaban al importar. `package-lock.json` no cambió.
- Las cifras confirman las del documento (112 pruebas, 98,3 %, 941 en total). `docs/contexto/testing.md` todavía dice "35 pruebas en 5 archivos" y "34,92 %": se corrige en la Fase 2.
- Al cargar la API aparecen avisos `Python-dotenv could not parse statement` (líneas 1, 6, 8, …): algún `.env` local tiene líneas que dotenv no entiende. No afecta las corridas; se revisa en la Fase 2 sin mostrar valores.

## Cobertura de API y agente (14/12/2026, `scripts/cobertura_local.ps1`, con artefactos)

| Componente | Líneas | Combinado (líneas + ramas) | Sentencias |
|---|---|---|---|
| API (incluye `scripts/_score_common.py` y `_audit_common.py`) | **95,55 %** | 94,42 % | 3.640 |
| Agente | **93,71 %** | 93,15 % | 1.240 |

El documento dice 95,36 % en la API (medición del 16/11) y 93,71 % en el agente.

## Fases 2 a 4 — después de los cambios (solo frontend y documentación)

| Validación | Resultado |
|---|---|
| Frontend `npm run lint` / `tsc -b` / `npm run build` | sin errores |
| Frontend `npm test` | 15 archivos, **128 pruebas** aprobadas; piso de cobertura cumplido |
| Cobertura del frontend | líneas **99,28 %** (968/975) · sentencias 98,1 % · ramas **93,55 %** (784/838) · funciones 99,13 % |
| Total de pruebas automatizadas | 596 + 233 + 128 = **957** |
| pytest API y agente, regresión, demo en dry-run | No se volvieron a correr: ninguna fase cambió archivos Python ni artefactos. Valen los resultados de la Fase 0 |

Cifras para el documento: frontend **128 pruebas en 15 archivos, 99,28 % de líneas (98,1 % de sentencias)**, total **957**, API **95,55 %**. El frontend ahora tiene piso de cobertura en el CI.
