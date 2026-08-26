# Auditoría frontend/ — seguimiento 2026-08-26

Rama `analysis/auditoria-frontend`, creada desde `analysis/gap-5a-dia-intermedio` (working tree
limpio). 100% read-only — sin fixes aplicados, mismo criterio que las auditorías previas de
`api/`, `agent/` y la auditoría frontend anterior. Esta sesión es un **seguimiento**, no una
auditoría desde cero: `docs/general/auditoria_seguridad_mantenibilidad_frontend.md` (2026-08-24,
17:18) ya cubrió el árbol completo con las mismas 4 categorías. Un commit posterior el mismo día
(`602d549`, 17:42 — 24 minutos después) resolvió varios de sus hallazgos. Esta sesión: (1)
re-verifica cada hallazgo de esa auditoría contra el código actual, (2) agrega lo que cambió desde
entonces, y (3) suma dos categorías que esa auditoría no pudo ejecutar en su momento (`npm audit`
con datos reales, comparación campo a campo Zod↔Pydantic).

## Chequeo previo solicitado — P1/M2 (agent/, no frontend/)

Antes de arrancar, confirmado por lectura de código + git log (no solo por documento):

- **P1** (tres barridos `psutil.process_iter()` por ciclo, uno por colector) — **CERRADO**.
  `agent/main.py:230-232` toma un único snapshot por ciclo y lo pasa a los tres colectores vía
  `collector.poll(procesos)`; `collectors.py` ya no llama `process_iter()` internamente.
- **M2** (filtro de proceso triplicado en `enforcement.py`×2 + `collectors.py`) — **CERRADO**.
  Extraído a `agent/process_filter.py::matches_process_filter()`, importado en ambos módulos
  (`collectors.py:52`, `enforcement.py:54,237,273`).
- Ambos fixes viven en el commit `d37837d` ("agente terminado", 2026-08-24), documentado en
  `docs/general/fixes_p1_m2_agent.md`. Nota aparte, no P1/M2: `Enforcer` (`enforcement.py:235,
  271,350`) sigue llamando `psutil.process_iter()` directo en sus propios métodos — a propósito,
  son llamadas reactivas de enforcement, no el loop de polling que P1 apuntaba.

No bloquea el resto de esta sesión. Sin cambios de código en `agent/` en esta rama.

---

## Re-verificación de la auditoría del 2026-08-24

| # | Hallazgo original | Estado hoy |
|---|---|---|
| 1.1 | `client.ts get()` nunca manda `X-API-Key` | **Contradicho por el código actual** — ver 1.1' abajo, no solo drift de fecha |
| 1.2 | `readOnly`/rol no wired en `/umbrales` | **RESUELTO** (commit `602d549`) |
| 1.3 | `.env.example` con comentario de login desactualizado | **RESUELTO** (mismo commit, comentario reescrito) |
| 1.4 | `hasDashboardKey()` muerta | **RESUELTO** (función borrada de `dashboardAuth.ts`) |
| 2.1 | Duplicación páginas de listado | Vigente, sin cambios |
| 2.2 | Duplicación 5 forms de `/umbrales` | Vigente, sin cambios |
| 2.4 | Prop `readOnly` muerta | **RESUELTO** (consecuencia de 1.2) |
| 2.5 (obs. 13 docker) | `docker-compose.yml` con var retirada | Vigente, sin cambios (Docker deprioritizado, confirmado CLAUDE.md) |
| 3.1 | `POLL_INTERVAL_MS` 2s vs. 7s documentado | **Parcialmente resuelto** — ver 3.1' abajo |
| 3.3 | Bundle recharts 764kB | Vigente, sin cambios |
| 4.1 | `isError` no chequeado en `UserDetailPage` | **RESUELTO** (mismo commit `602d549`) |
| 4.2 | Triaje ad-hoc sin retry en secciones de `/umbrales` | Vigente, sin cambios |

Todo lo marcado "vigente, sin cambios" se re-confirmó por lectura directa del archivo señalado en
el doc original, no se re-explica acá — ver esa sección del documento previo.

### 1.1' [ACTUALIZADO] El comentario de la propia auditoría anterior sobre `get()` es incorrecto

El hallazgo 1.1 de `auditoria_seguridad_mantenibilidad_frontend.md` afirma "`get()` nunca manda
`X-API-Key`". Falso en el código actual: `frontend/src/api/client.ts:48-53` — `get()` sí manda
`X-API-Key` cuando hay key disponible, con un comentario explícito justificándolo (líneas 45-47:
"Mismo tier dashboard que las rutas de escritura: el backend gatea todas las rutas de lectura con
`require_api_key`... que acepta la key de admin como superset"). No es un hallazgo de seguridad —
mandar la key en lecturas es intencional y coherente con que el backend también exige
`require_api_key` en GET — es una corrección al propio texto de la auditoría previa, para que no
se arrastre el dato equivocado a una tercera sesión.

**Severidad:** informativo · **Costo:** trivial (corregir la frase en el doc anterior, o dejar
esta nota como fe de erratas)

### 3.1' [ACTUALIZADO] Discrepancia de documentación cerrada; pregunta de fondo sigue abierta

`docs/general/verificacion_poll_2s_20260824.md` (mismo commit `602d549`) ya sincronizó `2000` (no
`7000`) en `CLAUDE.md:30`, `docs/frontend/arquitectura_frontend.md` (9 ocurrencias) y
`arquitectura_actual.md` (2 ocurrencias) — confirmado por re-grep de `7000|7s|7 segundos` sin
resultados fuera de los documentos históricos que deliberadamente no se tocan (fechados antes del
cambio del 2026-08-17). La discrepancia doc↔código que señalaba 3.1 ya no existe.

Lo que sigue sin resolver, según ese mismo documento: la verificación de cadencia real en
navegador (sin herramienta de automatización disponible) y la medición server-side de requests/s
(bloqueada por un error de entorno no relacionado — `numpy` 2.x incompatible con la versión de
`tensorflow` instalada al intentar levantar la API local, ver `api/requirements.txt` líneas 17/19
sin pin de versión; problema de `api/`, no de `frontend/`, fuera de alcance de esta auditoría).
`UserDetailPage.tsx` sigue montando 3 pollers concurrentes a 2s (`useUserScore`, `useUserHistorial`,
`useUserEventosRecientes`) — el volumen de tráfico que 3.1 señalaba no cambió, solo la
documentación que lo describe.

**Severidad:** bajo (era medio; bajó porque la inconsistencia doc↔código, la parte más grave, ya
se corrigió) · **Costo:** n/a — deuda de verificación, no de código

---

## Hallazgos nuevos de esta sesión

### N1 [NUEVO] 4 vulnerabilidades reales en dependencias (`npm audit`), incluyendo una directa

La auditoría anterior no tenía acceso a base de CVEs en vivo y concluyó "nada obsoleto a simple
vista". Corriendo `npm audit --json` sobre el lockfile real (`frontend/package-lock.json`, 150
dependencias resueltas):

| Paquete | Severidad | Advisory | Alcance | `fixAvailable` |
|---|---|---|---|---|
| `react-router-dom` | **alto** | GHSA-qwww-vcr4-c8h2 — CSRF bypass en modo RSC, ejecuta una action antes de la respuesta 400 | **Directa** (`package.json`, `^7.18.1`) | sí |
| `react-router` (transitiva de la anterior) | alto | mismo advisory, rango `7.12.0–7.18.1` | vía `react-router-dom` | sí |
| `nanoid` | alto | GHSA-2v37-7h3g-55p8 — generador custom con `size=0` puede loopear indefinidamente (CWE-835) | transitiva: `vite@8.1.5 → postcss@8.5.19 → nanoid@3.3.16` | sí |
| `postcss` | moderado | GHSA-fxqj-rqcc-2cmp — fix incompleto de un CVE anterior, lee `.map` arbitrarios si `from` no está seteado | transitiva vía `vite` | sí |

Total: 1 moderado + 3 altos, 0 críticos (`npm audit --json`, sección `metadata.vulnerabilities`).
`react-router-dom` es dependencia directa de producción — el CSRF descrito requiere el modo RSC de
React Router (no confirmado si esta app lo usa; `App.tsx` usa `react-router-dom` con
`createBrowserRouter`/rutas clásicas, no el modo RSC experimental — impacto práctico probablemente
bajo, pero no descartado sin confirmar). `nanoid`/`postcss` son transitivas de `vite` (devDependency,
no viaja al bundle de producción) — su superficie real de ataque es la máquina de desarrollo/build,
no el usuario final del dashboard.

**Severidad:** medio (alto por CVSS nominal, pero impacto práctico acotado por ser RSC-específico
en un caso y dev-only en los otros dos) · **Costo:** bajo — las 4 tienen `fixAvailable: true`
(bump de versión, sin cambio de major aparente para react-router-dom 7.18.1→7.18.2+); validar con
`npm audit fix` en una sesión aparte, con `npm run build` después para confirmar que nada rompe.

### N2 [NUEVO] `EventoScoreOutSchema` (Zod) le falta el campo `accion_id` que el backend sí manda

`api/app/scoring/schemas.py:64-77` (`EventoScoreOut`, usado por `GET /usuarios/{uid}/score`) tiene
tanto `accion_sugerida: str` como `accion_id: str | None = None`. El Zod correspondiente,
`frontend/src/types/schemas.ts:12-22` (`EventoScoreOutSchema`), solo declara `accion_sugerida` —
sin `accion_id`. Comparado con `EventoRecienteItemSchema` (mismo archivo, línea 71), que sí declara
`accion_id: z.string().nullable()` para el endpoint de eventos recientes — la asimetría es entre
dos schemas del mismo archivo, no falta de convención.

Consecuencia práctica acotada: Zod por defecto descarta (no falla) claves no declaradas en
`.object()`, así que esto no rompe el parseo — simplemente el dato de `accion_id` que llega en la
respuesta de `/usuarios/{uid}/score` nunca llega a `UserScoreCard`/`UserDetailPage.tsx`, que hoy
solo usan `accion_sugerida` (el texto legible). No se encontró ningún lugar donde la UI necesite el
`accion_id` crudo de ese endpoint específico — por ahora es drift de esquema sin síntoma visible,
pero es exactamente el tipo de desalineación que un cambio futuro en el backend (agregar un campo,
esperar que el frontend lo use) pisaría en silencio.

**Severidad:** bajo · **Costo:** trivial (agregar `accion_id: z.string().nullable()` al schema,
consistente con `EventoRecienteItemSchema`)

### N3 [NUEVO] Rol `operador` ahora extendido a `UserDetailPage.tsx`, más allá de `/umbrales`

Efecto colateral positivo del commit `602d549`, no señalado explícitamente en ningún doc de esa
sesión: el botón "Borrar usuario (demo)" ahora está `disabled={isOperador}` con
`title="Requiere rol admin"` cuando corresponde (`UserDetailPage.tsx:65-66`) — la auditoría previa
(1.2, párrafo final) había señalado este botón como "mismo hueco de rol" que los forms de
`/umbrales`. Ya no es así; se resolvió junto con el fix principal aunque no era el foco original
del hallazgo.

**Severidad:** n/a (mejora confirmada) · **Costo:** n/a

---

## Recomendación priorizada

1. **`npm audit fix` en sesión aparte** (N1) — costo bajo, las 4 vulnerabilidades tienen fix
   disponible sin bump de major visible; validar build después. Priorizar `react-router-dom` por
   ser dependencia directa, aunque el impacto práctico del CSRF sea dudoso sin modo RSC activo.
2. **Agregar `accion_id` a `EventoScoreOutSchema`** (N2) — costo trivial, cierra la asimetría con
   `EventoRecienteItemSchema` y evita que un futuro consumo de ese campo se pierda en silencio.
3. **Corregir la frase de 1.1 en la auditoría del 2026-08-24** (1.1') — costo trivial, es solo
   higiene documental para que no se arrastre un dato falso.
4. Los hallazgos aún vigentes de la auditoría anterior (2.1, 2.2, 3.3, 4.2, obs. 13 docker)
   mantienen la misma prioridad que ya tenían ahí — no se degradó ni se agravó ninguno en esta
   sesión; ver ese documento para el detalle completo de cada uno.
5. **3.1' (cadencia real de polling)** queda como deuda de verificación, no de código — retomar
   solo si se resuelve primero el problema de entorno de `api/` (`numpy`/`tensorflow`, fuera de
   alcance de este documento) para poder levantar la API local y medir.
