# 00 · Índice de la documentación de estudio (defensa 27/10)

Base: rama `estudio/defensa-27-10`, creada desde `fix/e75-limitaciones-menores` @ `8e70724`. Generado el 2026-10-21, solo lectura. Reglas: todo dato con `ruta:línea`; lo que falta se marca «NO ENCONTRADO».

| # | Archivo | Contenido | Estado |
|---|---|---|---|
| 00 | `00_indice.md` | Este índice | ✅ hecho |
| 01 | `01_mapa_del_repo.md` | Árbol, 5 subsistemas y cómo correrlos, diagramas Mermaid, variables de entorno, artefactos del modelo, estado de git y diferencia con `b499fa3` | ✅ hecho |
| 02 | `02_agente_pep.md` | Agente Windows: arranque y flags, colectores, debouncer, `EventFactory`, `ScoringClient`, buffer JSONL, circuit breaker, enforcement (icacls, procesos), verificación E90 | ✅ hecho |
| 03 | `03_api_endpoints_y_seguridad.md` | Los 34 endpoints (método, ruta, nivel, credencial, esquemas, función:línea), autenticación (keys de agente, login, sesión 8 h, modo estricto), validación de ingesta, auditoría de políticas, verificación E90 | ✅ hecho |
| 04 | `04_motor_de_scoring.md` | Recorrido de `POST /eventos` paso a paso, Isolation Forest, LSTM, combinación y línea base personal, decaimiento, niveles/piso/XAI con ejemplo numérico, drift, verificación E90, 10 preguntas de jurado | ✅ hecho |
| 05 | `05_estado_y_persistencia.md` | Claves Redis (18 patrones, TTL), `UserScoringState`, tablas Postgres (columnas, índices, RLS), hash chain línea por línea, `DELETE /usuarios/{uid}`, verificación E90 | ✅ hecho |
| 06 | `06_reentrenamiento_y_pipeline.md` | Fase1–6 + auditorías, particiones, hiperparámetros, planificador, gate de no inferioridad, verificación E90, 8 preguntas de jurado | ✅ hecho |
| 07 | `07_coldstart_iam_notificaciones.md` | Cold-start (umbral 20, atenuación de acción), IAM (`IAMProvider`, Mock/Keycloak/Entra/Chain, caché, UEBA→IAM), notificaciones (cooldown, STARTTLS, Gemini y sus controles) | ✅ hecho |
| 08 | `08_dashboard.md` | Las 9 pantallas, login y token en `sessionStorage`, roles, polling 2 s, Zod, paleta por nivel, auditoría de lógica de negocio en el frontend | ✅ hecho |
| 09 | `09_infra_y_ci.md` | Terraform recurso por recurso, Caddy, primer arranque, releases, CI (4 jobs), verificación E90 y 8 preguntas de jurado | ✅ hecho |
| 10 | `10_pruebas_y_benchmark.md` | Inventario de tests (667 casos), E2E PDP→PEP, scripts de regresión/latencia/RNF-02/hash chain/cobertura, benchmark S1–S7 (DEV/HOLDOUT, bootstrap), verificación E90 | ✅ hecho |
| 11 | `11_trazabilidad_y_discrepancias.md` | Tabla RF-01…RF-34 y RNF-01…RNF-15 (implementación, tests, estado doc vs. código), discrepancias consolidadas por gravedad, comentarios obsoletos y código muerto | ✅ hecho |
| 12 | `12_preguntas_de_codigo.md` | 25 preguntas técnicas con archivo:línea y recorrido de 5 minutos para mostrar el código en vivo | ✅ hecho |

Los archivos opcionales que figuraban antes (05b, 06b, 08b, 09b, y los antiguos 10 «benchmark», 11 «infra y CI» y 12 «guía de defensa») quedaron absorbidos: el contenido de seguridad transversal está en 03 §2 y 08 §2; IAM/Keycloak/Entra en 07 §2; infraestructura en 09; el benchmark en 10; la guía de preguntas en 04, 06, 09 y 12.
