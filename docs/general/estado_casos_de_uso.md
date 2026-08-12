# Estado de los casos de uso — snapshot 2026-08-12

> Documento nuevo, generado para dar contexto rápido y actualizado (ej. a Claude Code Web u
> otro colaborador sin memoria de sesiones previas). No reemplaza las fuentes primarias, las
> resume y cruza contra código:
> - `docs/general/requerimientos_funcionales_50porciento.md` — definición de CU-01 a CU-04,
>   RF/RNF/HU (fuente de la verdad para requerimientos).
> - `docs/general/checklist_cumplimiento_50.md` — auditoría RF/RNF contra código, con
>   file:line.
> - `auditoria_demo_50.md` (raíz del repo) — inventario de scripts/docs de demo por CU.
> - `demo_50/` (raíz) — empaquetado de material de demo para CU-01/CU-02.
>
> Este snapshot puede desactualizarse. Ante duda, las fuentes de arriba mandan, y ante duda
> entre docs y código, el código manda (ver `CLAUDE.md`).

No existe una carpeta llamada "casos de uso" en el repo — el proyecto define 4 CU (CU-01 a
CU-04) dentro del documento de requerimientos funcionales de arriba.

## Resumen ejecutivo

| CU | Descripción | Alcance declarado | Estado real (verificado contra código) |
|---|---|---|---|
| CU-01 | Detección de desviación conductual + aislamiento automático del proceso | Dentro del hito 50%, implementación completa | **Implementado y demoable end-to-end** |
| CU-02 | Ajuste de umbrales y políticas desde el dashboard | Dentro del hito 50%, implementación completa | **Implementado, con 1 gap documentado** (alta de reglas nuevas). Login ya conectado y verificado (gate de UX/routing; la autorización real sigue siendo `X-API-Key`, sin cambios) |
| CU-03 | Reentrenamiento periódico del modelo | Fuera de alcance del 50%, solo diseño documentado | **No implementado** — solo una preferencia de periodicidad persistida, sin pipeline |
| CU-04 | Alta de usuario nuevo / cold-start | Fuera de alcance del 50%, solo diseño documentado | **No implementado** — cero código |

Ningún documento del repo sobre-declara el estado de estos 4 CU: la propia
`requerimientos_funcionales_50porciento.md:17` marca CU-03/CU-04 como "fuera de alcance ni de
la implementación ni de la demo de esta entrega" desde su encabezado.

---

## CU-01 — Detección de desviación conductual y aislamiento automático

**Flujo:** agente captura evento → API calcula score híbrido (IsoForest + LSTM) + decay →
si supera umbral, responde con acción concreta → agente ejecuta localmente → queda registrado.

**Evidencia de implementación:**
- Captura: `agent/collectors.py` — `FileSystemCollector` (:111), `ProcessCollector` (:193),
  `AppAccessCollector` (:234), `NetworkCollector` (:291). Cubre exactamente los 4 tipos de
  evento que describe `CLAUDE.md` (filesystem, procesos, apps vigiladas, red).
- Scoring: `api/app/scoring/hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`.
- Demoable: `scripts/demo_exfil.py` (caso real, ráfaga de archivos + kill de proceso),
  `scripts/ensayo_demo_pep.py` (rehearsal seguro, in-process, `SCORING_FAKE_REDIS=1`),
  `scripts/caso_bajo_riesgo.py` (caso "bueno" — usuario normal se mantiene en bajo/medio,
  agregado 2026-08-12 para cubrir un gap señalado en `auditoria_demo_50.md`).

**Gaps conocidos, aceptados a propósito:**
- RF-02 (canal seguro): sin TLS entre agente y API — decisión de alcance, no bug.
- RNF-06 (reversibilidad de `terminar_procesos`): bug de exit code en `--revert` documentado
  en `auditoria_demo_50.md`, no bloqueante para la demo.

**Veredicto:** el caso de uso central del PFI, el más maduro y el único con evidencia de
ejecución real (no solo rehearsal).

---

## CU-02 — Ajuste de umbrales y políticas desde el dashboard

**Flujo:** admin loguea → ve usuarios con score en tiempo real → modifica umbral/regla → API
valida y persiste → aplica a próximas evaluaciones sin reiniciar nada → queda historial.

**Evidencia de implementación:**
- `ThresholdsForm.tsx`, `AccionesForm.tsx` (frontend) → `PUT /config/umbrales`,
  `PUT /config/acciones` → `config_store.py:57-108` (validación de rangos/acciones).
- Auditoría de cambios: `AuditoriaPage.tsx` + tabla `historial_politicas`.
- Catálogo completo de 6 acciones demostrado por `scripts/catalogo_acciones.py`
  (agregado 2026-08-12) vía `PUT /config/acciones`.

**Login del admin — corregido 2026-08-12 (estaba desactualizado):** el checklist previo
decía "desconectado" citando un comentario en `ThresholdsConfigPage.tsx:19-22` que quedó
obsoleto — el commit `27ed13a` ("login con admin", 2026-08-09) lo cableó *después* de esa
nota. Verificado hoy contra el código actual: ruta `/login` montada
(`frontend/src/App.tsx:115`), `ProtectedShell()` redirige ahí si no hay rol de sesión
(`App.tsx:87-90`), `LoginPage.tsx` llama `POST /auth/login` (`api/app/scoring/auth.py:62-80`)
con credencial fija `admin`/`admin` (override por env `ADMIN_PASSWORD`), sin roles reales ni
hashing fuerte. Es un gate de UX/routing vía `sessionStorage`
(`frontend/src/lib/dashboardAuth.ts`) — no reemplaza ni mejora la autorización de fondo: los
`PUT /config/*` siguen protegidos exactamente igual por `X-API-Key`
(`require_api_key`/`require_admin_key`, `auth.py:42-59`), sin cambios.

**Gaps conocidos, aceptados a propósito (RF-13, nota de alcance explícita en la fuente):**
- **No se pueden crear reglas nuevas**, solo editar los 4 niveles fijos (bajo/medio/alto/critico)
  — el RF original hablaba de "definir una nueva regla de política", no implementado así.
- Sin dimensión "rol"/"departamento" — descartada por no existir esa info en CLUE-LDS
  (nota de alcance explícita en RF-12/RF-13 de la fuente).

**Veredicto:** el flujo de configuración, incluido el login, funciona de punta a punta; el
único gap remanente es no poder crear reglas nuevas más allá de los 4 niveles fijos (RF-13).

---

## CU-03 — Reentrenamiento periódico del modelo — FUERA DE ALCANCE DEL 50%

**Estado real:** no hay pipeline de reentrenamiento reutilizable en el repo. Lo único que
existe es configuración de una *preferencia* de periodicidad:
- `PUT /config/reentrenamiento` persiste `periodo_dias` en Redis (`config_store.py`,
  `REENTRENAMIENTO_REDIS_KEY`), con validación de rango 1–365 días.
- `reentrenamiento_automatico: bool = False` en `api/app/scoring/schemas.py:120` — flag
  informativo, no accionable; no hay scheduler, no hay background task, no hay proceso
  aislado de entrenamiento.
- Reentrenamiento real sigue siendo 100% manual vía notebooks `Fase1`–`Fase6`
  (`docs/api/xai_y_reentrenamiento.md`, sección 2, documenta esta decisión de diseño en
  detalle: no hay `train.py`, ni Makefile/DVC/MLflow, y `ml_core/main.py` es un stub muerto
  con CSV inexistente).

**Por qué no está implementado:** decisión explícita, no descuido — la propia fuente de
requerimientos lo marca "FUERA DE ALCANCE DEL 50%" en el título del módulo (RF-18 a RF-22) y
en la épica correspondiente (HU-08 a HU-10). RNF-10 (aislamiento del proceso de
reentrenamiento) también queda sin implementar por la misma razón.

**Veredicto:** documentado a nivel de diseño para dejar registrado el alcance final del PFI,
sin código funcional. No hay script de demo para este CU porque no hay nada que demostrar.

---

## CU-04 — Alta de usuario nuevo y cold-start — FUERA DE ALCANCE DEL 50%

**Estado real:** cero código. No existe estado "en período de aprendizaje", ni umbral mínimo
de días/eventos para salir de él, ni vista diferenciada en el dashboard, ni transición
automática. Grep sobre `api/` para conceptos de cold-start/calibración/período de aprendizaje
no devuelve resultados.

**Relación con XAI:** el gap de baseline personal por usuario (ver
`docs/api/xai_y_reentrenamiento.md`, sección "Limitaciones actuales", y
`docs/general/analisis_sistema_completo_post50.md` sección 4) es precisamente el mecanismo
que CU-04 iba a resolver — hoy un usuario nuevo se compara contra la población de
entrenamiento desde el primer evento, sin período de gracia.

**Por qué no está implementado:** igual que CU-03, marcado "FUERA DE ALCANCE DEL 50%" de
forma explícita en la fuente (RF-23 a RF-27, HU-11 a HU-13).

**Veredicto:** documentado a nivel de diseño únicamente. Es la brecha más citada en el
análisis de viabilidad (`analisis_sistema_completo_post50.md`) como la más relevante a
resolver en la segunda mitad del PFI.

---

## Para quien retome el trabajo (ej. Claude Code Web)

- Lo demoable hoy es CU-01 completo y CU-02 completo salvo alta de reglas nuevas (RF-13),
  login incluido. Cualquier pedido de "demo" o "mostrar
  el sistema funcionando" debe apoyarse en `scripts/ensayo_demo_pep.py` (seguro, in-process) o
  `scripts/demo_exfil.py` (real, toca `DEMO_ROOT`).
- CU-03 y CU-04 son trabajo de diseño ya hecho, cero código — si se pide implementarlos,
  es una feature nueva grande, no un "completar lo que falta". Requiere decisión del autor
  antes de empezar (ver `CLAUDE.md`, "Cuándo pedir confirmación al autor antes de avanzar"),
  y toca decidir primero el pipeline de reentrenamiento real y el mecanismo de baseline
  personal.
- El gap de XAI para LSTM (documentado en `docs/api/xai_y_reentrenamiento.md`) es una mejora
  incremental sobre CU-01, no un CU nuevo — no confundir con CU-03/CU-04.
