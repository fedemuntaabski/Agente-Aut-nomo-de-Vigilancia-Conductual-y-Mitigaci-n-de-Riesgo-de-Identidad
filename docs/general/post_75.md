# Pendientes post 75 %

Fecha: 2026-10-14. Rama de referencia: `feature/vista-explicacion-umbral`.

Este documento junta lo que queda pendiente **después de la entrega del 75 % y la demo del 20/10**. Sale de cuatro fuentes:
- lo conversado en la sesión del 14/10 (vista de explicación, revisión visual, seguridad del agente);
- la matriz de trazabilidad (`docs/verificacion/e75_matriz_trazabilidad.md`, hallazgos H-b y H-c);
- el diagnóstico de la demo (`docs/verificacion/e75_demo_diagnostico.md`) y la verificación pre-entrega (`docs/verificacion/e75_preentrega.md`);
- las limitaciones conocidas que ya figuran en `CLAUDE.md`.

Nada de esto bloquea la demo. Lo que sí hay que hacer **antes** del 20/10 está resumido en §0, como recordatorio.

Prioridad: **P1** = conviene hacerlo primero (un evaluador lo puede notar, o es un riesgo real); **P2** = mejora clara; **P3** = deseable o a futuro.
Esfuerzo: **S** (horas), **M** (1–2 días), **L** (más).

---

## 0. Recordatorio: antes del 20/10 (no es post 75 %)

- [ ] `infra\deploy\estado.ps1` para confirmar qué release corre en la EC2. Según la documentación es `e1e7450`; no se pudo verificar porque faltaban credenciales.
- [ ] `desplegar_frontend.ps1`: los cambios de frontend del 14/10 no están en la nube.
- [ ] Ensayar la PC del compañero con el agente real: `agent_id` exacto, consola elevada y `--api-url https://<host>.sslip.io/api`.
- [ ] Login admin y operador en la EC2 desde el navegador.
- [ ] `SCORING_ADMIN_KEY` de SSM (no la de `api/.env`), `notif_niveles` desactivado o aceptar los mails, `--no-notify` con la admin key fija.
- [ ] No levantar la API local contra el Redis real con la EC2 prendida.
- [ ] Ensayar las 6 escenas: el detalle de usuario cambió (histórico como frase, tabla en español, 1 decimal).

---

## 1. Seguridad del agente (PEP)

El agente corre en la máquina del usuario vigilado, que puede ser el atacante. No se puede blindar del todo; el objetivo realista es **detectar** cuando lo atacan y **limitar** lo que se puede hacer con él.

**Ya cubierto:** key por agente (hash en Redis, revocable, atada a `agent_id` y `uids`), HTTPS obligatorio fuera de loopback con certificado validado (no hay `verify=False`), el agente no decide el nivel y solo actúa dentro de `DEMO_ROOT`, y dedup de eventos en la API.

| # | Pendiente | Por qué | Prioridad | Esfuerzo |
|---|---|---|---|---|
| S1 | **Latido (heartbeat)** del agente y estado "agente sin reportar" en el dashboard | Hoy, si el usuario cierra el agente, la API no se entera: el uid queda "en silencio" con su último nivel. Es el ataque más simple y probable. | P1 | M |
| S2 | Flags `--hora-simulada` y `--country` habilitados solo en modo demo | Permiten mentir sobre la hora y el país, justo las señales que más pesan en el modelo (ver §4). | P1 | S |
| S3 | Guardar `SCORING_AGENT_KEY` cifrada (DPAPI / Windows Credential Manager) en vez de una variable de entorno en claro | Cualquiera con acceso a la PC la puede leer. | P2 | S |
| S4 | Agente como **servicio de Windows** con reinicio automático | Hoy se mata desde el Administrador de tareas. | P2 | M |
| S5 | Detección del lado de la API de huecos o patrones raros (sin eventos en horario habitual, eventos fuera de orden) | La API confía en lo que manda el agente (`CLAUDE.md`, "Supuestos de diseño"). Firmar eventos no alcanza porque la clave vive en la misma PC. | P3 | L |
| S6 | Sección **"modelo de amenazas del agente"** en el documento del PFI | Muestra que la limitación está entendida y es coherente con lo que ya declara `CLAUDE.md`. | P1 | S (documental) |

Fuera de alcance, y declararlo así: la protección anti-manipulación tipo EDR (drivers de kernel) y mTLS con certificado por dispositivo.

---

## 2. Hallazgos de la matriz de trazabilidad (`e75_matriz_trazabilidad.md`)

### 2.1 Arreglar en código (chicos)

| # | Hallazgo | Arreglo | Prioridad | Esfuerzo | ¿Redesplegar? |
|---|---|---|---|---|---|
| H-c3 | El estado vacío del listado de usuarios usa `colSpan={6}` con 7 columnas | `UsersListPage.tsx`: `colSpan={7}` | P1 | S | Frontend |
| H-b2 | El mail con Gemini envía el **uid** al servicio externo. Choca con lo declarado sobre privacidad y transferencia internacional (objetivo 8 / §9.5). | `notifications.py` (`_armar_datos_gemini`): omitir o seudonimizar `usuario`; ajustar `test_notificaciones_gemini.py::test_payload_separa_reglas_y_datos` | P1 | S | API |
| H-c4 | El mail dice "de lo habitual **para este usuario**", pero el z-score es contra la población de entrenamiento | Texto de `notifications.py` (`GEMINI_REGLAS`). El dashboard ya lo aclara en la vista de explicación. | P1 | S | API |
| H-b3 | `historial_scores` es la única tabla sin RLS en el DDL | Migración `011` con `ALTER TABLE historial_scores ENABLE ROW LEVEL SECURITY;`, a correr a mano en Supabase. Confirmar que la API sigue conectando. | P2 | S | No (es de base) |
| H-b7 | El gate RF-21 lee métricas y recarga modelos dentro del event loop de la API (bloquea `/eventos` mientras tanto) | `metricas_service.py`: `asyncio.to_thread` para `metricas_benchmark`/`precondicion`/`reload_artifacts`, más una prueba de que el loop no se bloquea | P3 | S/M | No (el scheduler está apagado en la EC2) |

### 2.2 Declarar en el documento (no programar antes de la entrega final)

Programar cualquiera de estos cambia el modelo de datos o el contrato agente↔API. Conviene corregir el `.tex`:
- **H-b1**: el reentrenamiento exporta **todos** los eventos crudos, no "los nuevos desde el último entrenamiento". Si se arreglara en código: filtro `--desde` en `export_clue_combinado.py`, y que el scheduler no dispare sin eventos nuevos.
- **H-b4**: no hay registro por evento de puntaje, nivel, acción y explicación en Postgres; solo la lista acotada de Redis y el historial diario.
- **H-b5**: `alertar` y `notificar_admin` no se confirman a la API.
- **H-b6**: el agente conserva un mapeo de respaldo nivel→acción (`agent/enforcement.py`, `NIVEL_TERMINAR_PROCESO = "alto"`). Si se programara: eliminar `_apply_nivel` y `NIVEL_*`.
- **H-c1**: el criterio de promoción tiene 13 casos de prueba, no 11.
- **H-c2**: el contrato del evento lleva más campos que los listados en RNF-08 (`pid`, `agent_id`, `countryCode`, `isLocalIP`, `role`, nombre anterior).
- **H-c5**: las tablas son "de solo inserción **para la aplicación**" (el rol propietario podría hacer UPDATE/DELETE).
- **H-c6**: alinear la Tabla 4.X con los CU (RF-09, RF-28 a RF-30).
- **H-c7**: la API escucha en loopback recién después de instalar Caddy; solo importa si se describe la creación desde cero.

---

## 3. Frontend (revisión visual del 14/10)

Detalle completo en `docs/frontend/revision_visual_20261014.md`. Lo aplicado (Q1–Q18) ya está ahí; quedan:

| # | Pendiente | Prioridad | Esfuerzo | Nota |
|---|---|---|---|---|
| F1 | "Por qué" de la `UserScoreCard`: una línea diminuta con todo junto. Reemplazarla por las frases de `featureFrase()` o sacarla. | P2 | S | Se dejó afuera porque está en todas las escenas; hacerlo después de la demo |
| F2 | Encabezado de Alertas con `PageHeader`, como el resto | P3 | S | Mueve la tabla ~20 px en una escena |
| F3 | Columna Acción del listado: mostrar la etiqueta corta. Requiere que `GET /usuarios` exponga `accion_id`. | P2 | S | Cambio de API (aditivo) + frontend |
| F4 | Faltan tildes en `ACCION_SUGERIDA` ("restriccion", "revision") | P2 | S | `hybrid_service.py`, del lado de la API |
| F5 | Logo con la bajada ilegible a 32 px: versión recortada (escudo + "UMBRAL") | P3 | S | Requiere editar el PNG |
| F6 | Favicon y notificación de escritorio con `/favicon.svg` genérico | P3 | S | |
| F7 | Colores de los niveles 5 y 6 siguen como "PROPUESTOS" en `index.css` | P3 | S | Aprobar o cambiar |
| F8 | Verificar móvil (~390 px) con la ventana sin maximizar; menú colapsable si se apunta a uso real | P3 | M | No se pudo probar el 14/10 |
| F9 | Caja "Umbral de aprendizaje" en `/umbrales` arranca un poco más abajo (descripción de 2 renglones) | P3 | S | Cosmético |
| F10 | Explicación por punto en el tooltip del gráfico (cada evento ya trae su `explicacion` desde A1) | P3 | S | Solo frontend |
| F11 | El frontend desplegado no queda ligado a un commit (`desplegar_frontend.ps1` usa solo timestamp) | P2 | S | Agregar el commit al id o al nombre del release |
| F12 | Fila de prueba en el log de reentrenamientos ("x", 1/1/2026) | P3 | S | Es un dato, no código: limpiar o ignorar |

---

## 4. Modelos y scoring (limitaciones ya decididas)

Ya están evaluadas y documentadas (`docs/analysis/informe_final_modelos.md`, `CLAUDE.md` "Estado final de los modelos"). **No se recomienda otra ronda** salvo evidencia nueva. Para la entrega final, solo asegurarse de que el documento las declare:
- **País dentro de v1**: `n_distinct_countries` y `country_changed` dominan. La detección "con país" y el crítico de la demo VPN salen de ahí.
- **LSTM sin señal secuencial** (permutar los 50 pasos no cambia el ranking) y salto 100 % ISO → 50/50 al cerrar el primer chunk; el 19,6 % de los uids nunca lo cierra.
- **Sesgo del RMS** del blend personal en usuarios inmaduros (decisión: documentar, no rediseñar).
- **Zona horaria**: v1 calcula horas en UTC; CLUE es Viena y el agente corre en Argentina.
- **Brecha de dominio**: modelos entrenados con logs de nube y usados con telemetría de host.
- **Explicación solo de IsolationForest** y contra la población de entrenamiento, no contra el propio usuario.

Pendientes técnicos abiertos en esta área:
- **Eventos tardíos** (P3, M): guard `is_backdated` incompleto en IsoForest y sin guard en LSTM/drift (`CLAUDE.md`, resiliencia agente↔API).
- **Promoción RF-21 con un modelo realmente nuevo** sin ejercitar (P2, M): correr Fase1-6 completo en un entorno descartable. Confirmar con el autor antes, porque sobreescribe `scripts/models/*`.
- **Calibración de `w_iso`, `regla_piso` y umbrales 40/70/90** (P3): siguen sin sweep propio; los candidatos de octubre no superaron al vigente.

---

## 5. Datos, privacidad e infraestructura

| # | Pendiente | Prioridad | Esfuerzo |
|---|---|---|---|
| D1 | **Retención de `eventos_crudos`**: sin TTL ni poda, crece sin límite (objetivo 8.10, brecha declarada) | P2 | M |
| D2 | **Anonimización de `uid`** en `eventos_crudos`: decisión consciente pendiente (RF-19) | P3 | M |
| D3 | **Versión en `/health`** (commit/release): hoy no hay forma de saber qué corre en la EC2 sin SSM | P2 | S |
| D4 | Pinear `tensorflow`/`numpy`/`pandas` en `api/requirements.txt` (la imagen resuelve otras versiones que el venv local) | P2 | S |
| D5 | Pinear las GitHub Actions por SHA (TODO en `ci.yml:20`) | P3 | S |
| D6 | `docker-compose.yml` roto (variable vieja, servicio api sin `scripts/`). Arreglarlo o sacarlo. | P3 | S |
| D7 | `legacy/`: código muerto confirmado. Borrarlo requiere confirmación del autor. | P3 | S |
| D8 | IAM síncrono en `POST /eventos` (aceptado). Reevaluar solo si crecen los uids concurrentes. | P3 | — |
| D9 | `IAM_PROVIDER=none` en la EC2: RF-28 a RF-30 solo se ven en local con el mock | P3 | — (declarar) |

---

## 6. Documentación y cifras

| # | Pendiente | Prioridad | Esfuerzo |
|---|---|---|---|
| C1 | La cobertura de la API no se reproduce exacta (93,52 % vs 93,9 % declarado). Volver a medir con `artifacts_v2/` en el commit citado, o citar `4b1c218`. | P1 | S |
| C2 | Conteo de pruebas: API 353 (no 352), total 530. Revisar `pruebas.tex` y `conclusiones.tex`. | P1 | S |
| C3 | `CLAUDE.md`: sección "Testing y validación" y "Discrepancias conocidas" desactualizadas. Sumar la vista de explicación y los cambios de frontend del 14/10. | P2 | S |
| C4 | La rama `e75/cierre` que nombraba la verificación no existe: corregir el nombre en el documento | P1 | S |
| C5 | Contradicción `DEMO.md:46` ("no elevado") vs la guía 19 ("elevado"): vale "elevado" | P2 | S |
| C6 | Docstring obsoleto en `personal_baseline_service.py:4-7` (dice que el baseline no participa del score) | P3 | S |
| C7 | Explicabilidad del dashboard: citar `docs/frontend/explicabilidad_vista_por_que.md` en el capítulo de XAI | P2 | S |

---

## Orden sugerido después del 20/10

1. **Primera semana**: C1, C2, C4 (cifras del documento); H-c3, H-c4, H-b2 (código chico); S6 y §2.2 (declaraciones en el `.tex`).
2. **Segunda semana**: S1 (latido) y S2 (flags de demo), F1 y F3/F4, D3 (versión en `/health`), H-b3 (RLS).
3. **Si sobra tiempo**: S3/S4, D1 (retención), promoción RF-21 con un modelo nuevo, el resto de P3.
