# RF-13 Alcance A — implementación: niveles de riesgo configurables (3 a 6)

Fecha: 2026-08-27. Rama: `feature/rf13-niveles-configurables` (creada desde `analysis/rf13-alcance`).
Implementa el Alcance A recomendado en `docs/general/rf13_alcance_diagnostico_20260827.md`.
**Sin commitear** — pendiente de confirmación explícita del autor.

## Qué se implementó

Principio aplicado en todo el cambio: el orden y la cantidad de niveles no son una config nueva —
se derivan ordenando `umbrales` por `low` ascendente, en runtime, tanto en backend como frontend.

### Backend

- **`api/app/scoring/schemas.py`**: `UmbralesConfig`/`AccionesConfig` pasaron de 4 campos Pydantic
  nombrados a `RootModel[dict[str, tuple[float,float]]]` / `RootModel[dict[str,str]]`, con
  `@field_validator("root")` exigiendo 3-6 entradas. `RootModel` preserva el wire format plano
  (`{"bajo": [0,40], ...}`, sin wrapper key) — verificado explícitamente porque un primer intento
  con un campo nombrado (`niveles: dict[...]`) rompía el contrato JSON existente.
- **`api/app/scoring/config_store.py`**: `_validate_umbrales` ahora exige `3 <= len <= 6` y ordena
  por `low` ascendente en vez de iterar `NIVEL_ORDEN`. `_validate_acciones`/`_validate_notif_niveles`
  ahora cruzan contra las keys de `umbrales` vigente (parámetro nuevo `umbrales_actuales` en
  `set_acciones`/`set_notif_niveles`, propagado desde `routes.py` vía `get_umbrales(get_artifacts())`
  en cada `PUT`). `NIVEL_ORDEN` (constante de módulo) se eliminó — sin otros usos en el repo.
- **`scripts/_score_common.py`**: `assign_nivel_con_piso` deriva el orden desde el mismo
  `thresholds` que recibió (no desde el global `NIVEL_ORDEN`), eliminando el riesgo de
  desincronización señalado en el diagnóstico. Si `nivel_piso` no está en `thresholds`, levanta un
  `ValueError` explícito antes del `.index()` críptico anterior.
- **`api/app/scoring/hybrid_service.py`**: `ACCION_SUGERIDA[nivel_sugerido]` → `.get(..., fallback)`.
- **`agent/enforcement.py`**: comentario actualizado para documentar que el fallback legacy
  (`_apply_nivel`, solo corre sin `accion_id`) sigue asumiendo los 4 nombres históricos —
  `_alcanza` ya devuelve `False`/fail-safe ante un nombre desconocido, sin cambios de lógica.

### Frontend

- **`types/schemas.ts`**: `NivelSchema` → `z.string().nullable()`. `NIVEL_ORDEN` (const de 4)
  eliminado; se agregó `derivarNivelOrden()` (ordena por `low`) y `NIVEL_ORDEN_DEFAULT` (fallback
  estático de carga). `UmbralesConfigSchema`/`AccionesConfigSchema`/`NotifNivelesConfigSchema` →
  `z.record(...)` con refine de 3-6 entradas donde aplica.
- **`types/index.ts`**: `Nivel` → `string | null`.
- **`hooks/useNivelOrden.ts`** (nuevo): wrapper sobre `useUmbrales()` (misma cache de React Query,
  sin fetch nuevo) que devuelve el orden real.
- **`lib/nivelDisplay.ts`** (nuevo): consolida los 9 `Record<nombre,X>` duplicados en funciones
  puras por **posición ordinal** (`nivelStyle`, `nivelLabel`, `nivelIndex`, `nivelPeso`,
  `nivelAccentClassName`, `nivelTextClassName`, `nivelRowAccentClassName`). Reemplazado en:
  `RiskBadge`, `ThresholdRangeEditor`, `ThresholdsForm`, `AccionesForm`, `NotificacionesForm`,
  `UsersListPage`, `AlertsPage`, `DemoToast`, `RecentActivityPanel`, `UserScoreCard`,
  `lib/riskDiff.ts`, `hooks/useDemoEvents.ts`.
- **Hallazgo fuera del diagnóstico original**: `lib/riskDiff.ts` tenía `NIVELES_RUIDOSOS = ['medio',
  'alto', 'critico']` (lista de nombres fija, sin fallback) que decidía qué eventos generan
  toast/notificación de escritorio en la demo. Un nivel 5º/6º con nombre custom hubiera quedado
  **silenciosamente excluido** de cualquier aviso, justo en el escenario que RF-13 habilita
  (niveles nuevos, más severos). Corregido a criterio posicional (`nivelIndex > 0`, mismo criterio
  que "no es el primer nivel"). Requirió threadear `nivelOrden` a través de
  `DemoNotificationsProvider.tsx` (via ref, mismo patrón que `snapshotsRef`/`timeoutsRef`) hasta
  `diffUsuarios()`, que ahora recibe `nivelOrden` como tercer parámetro.
- **`index.css`**: paleta nueva para posición 5 y 6 (ver sección siguiente).
- **`pages/AlertsPage.tsx`**: `ALERT_NIVELES` fijo → últimos 2 de la lista ordenada (ver sección
  "Decisiones marcadas para confirmación").
- **`hooks/useDemoEvents.ts`** (`useRowPulse`): el pulso de fila por nivel pasó a criterio
  posicional; niveles en posición ≥3 (incluye 5º/6º custom) reutilizan la animación `demo-pulso-
  critico` — no se agregaron variantes de color de pulso propias por posición, para no inflar la
  capa cosmética de demo por un detalle menor.

## Validación

1. **`npx tsc --noEmit`**: 0 errores. **`npm run build`**: OK (bundle 788kB, mismo warning de
   tamaño preexistente por `recharts`, sin relación con este cambio). Confirmado que las clases
   Tailwind nuevas (`risk-fifth-*`, `risk-sixth-*`) llegan al CSS compilado.
2. **`scripts/run_regression_test.py`: NO SE PUDO CORRER.** Falta el artefacto
   `reports/score_hibrido/ejemplos_decaimiento.csv`, generado únicamente por el pipeline offline
   completo (`Fase1`→`Fase6`, notebooks). Correr ese pipeline sobreescribe `scripts/models/*` y
   `CLAUDE.md` exige confirmación explícita del autor antes de hacerlo en un entorno que le
   importe — fuera de alcance de esta sesión, no se corrió. Esto es una limitación del entorno de
   esta sesión (mismo tipo de gap que documentan sesiones previas de fix de entorno Python), **no**
   causada por este cambio.
   - **Evidencia sustituta** (`fastapi.testclient.TestClient` + `SCORING_FAKE_REDIS=1`, pipeline
     real de `POST /eventos` con IsolationForest+LSTM cargados):
     - **Config default (4 niveles, sin `PUT`)**: evento sintético → `risk_score_hibrido =
       53.58220518675583`, `nivel_sugerido = "medio"` (dentro de `[40,70)`, umbral default) —
       igual que el comportamiento documentado antes del cambio.
     - **Config con 5 niveles** (`PUT /config/umbrales` con
       `bajo[0,20) medio[20,40) alto[40,70) critico[70,90) extremo[90,100.0001]`, `PUT
       /config/acciones` con 5 keys): el mismo evento sintético → mismo `risk_score_hibrido =
       53.58220518675583` (el score no depende de los umbrales, como se esperaba), `nivel_sugerido
       = "alto"` — correcto para el rango `[40,70)` del esquema de 5 niveles. `GET /config/umbrales`
       devuelve las 5 keys en el wire format plano esperado.
     - Validadores probados directamente (fake Redis): `set_umbrales`/`set_acciones` aceptan 3-6
       niveles y rechazan 2 y 7; `set_acciones` rechaza un mismatch de keys contra `umbrales`
       vigente; `assign_nivel_con_piso` con 5 niveles bucketea y aplica el piso correctamente;
       `nivel_piso` inexistente en `thresholds` levanta el `ValueError` explícito nuevo en vez del
       `.index()` críptico anterior.
   - **Argumento de equivalencia matemática para el caso default**: los 4 rangos default
     (`(0,40),(40,70),(70,90),(90,100.0001)`) ordenados por `low` ascendente producen exactamente
     `['bajo','medio','alto','critico']` — idéntico al `NIVEL_ORDEN` global que reemplazó. El
     refactor de `assign_nivel_con_piso` es una identidad matemática para el caso de 4 niveles
     default, no solo un test que "dio bien".
3. **Prueba manual contra Redis real (dashboard en browser): NO SE PUDO CORRER.** No hay servidor
   Redis disponible en este entorno de sesión (`localhost:6379` rechaza conexión). Sustituida por
   la verificación end-to-end con fake Redis del punto 2, que ejercita el mismo código de
   `hybrid_service`/`config_store`/`routes` — la única pieza no cubierta es el renderizado real en
   browser de los forms/badges con 5 niveles, que sí se validó por lectura de código (`tsc`
   confirma que todos los componentes tipan y compilan correctamente contra `Nivel = string |
   null` y el nuevo `useNivelOrden()`).

**Recomendación**: antes de dar por cerrado RF-13, correr `run_regression_test.py` en un entorno
con los artefactos de Fase6 generados, y hacer la prueba manual en browser contra Redis real
(`docker-compose` o Redis local) — ninguna de las dos estuvo disponible en esta sesión.

## Paleta de color propuesta para posición 5/6 — pendiente de aprobación visual

Nueva, sin precedente en el repo. Sigue el mismo criterio que los 4 colores existentes (valores
tomados de la paleta nombrada de Tailwind, no inventados):

| Posición | Dark (root)                                   | Light (`data-theme='light'`)     | Uso     |
|----------|------------------------------------------------|-----------------------------------|---------|
| 5º       | texto `#fb7185` (rose-400), fondo `rgba(190,18,60,.16)` | texto `#9f1239` (rose-800), fondo `#ffe4e6` (rose-100) | `Flame` (lucide) |
| 6º       | texto `#c084fc` (purple-400), fondo `rgba(147,51,234,.18)` | texto `#6b21a8` (purple-800), fondo `#f3e8ff` (purple-100) | `Skull` (lucide) |

Progresión: verde (bajo) → amarillo (medio) → naranja (alto) → rojo (crítico) → rosa/rojo intenso
(5º) → violeta (6º) — mantiene "más oscuro/intenso = más severo" sin repetir el rojo de `critico`.
**Requiere aprobación visual del autor** antes de mergear — no se validó contra el dashboard real
en browser (ver limitación de la sección anterior).

## Decisión marcada para confirmación: `ALERT_NIVELES`

`AlertsPage.tsx` generaba alertas para `['alto', 'critico']` (2 niveles fijos). Con niveles
dinámicos se cambió a **"los últimos 2 de la lista ordenada"** (`CANTIDAD_NIVELES_ALERTA = 2`,
constante en el archivo) — para el caso default (4 niveles) es exactamente el mismo comportamiento
que antes (`alto`+`critico`). Para 5-6 niveles, alerta sobre los 2 más severos sin importar su
nombre. **Es una decisión de producto tomada como default razonable, no confirmada por el autor**
— si se prefiere otro criterio (ej. "todos salvo el más bajo", o una cantidad configurable),
ajustar `CANTIDAD_NIVELES_ALERTA` o la lógica de `alertNiveles` en `AlertsPage.tsx`.

## Qué no se tocó (fuera de alcance explícito)

- `scripts/catalogo_acciones.py`, `caso_conexion_red.py`, `caso_bajo_riesgo.py`,
  `caso_app_no_monitoreada.py`, `demo_umbrales_config.py`: tienen sus propias copias de
  `NIVEL_ORDEN`/`{"bajo":0,...}` fijas de 4 — son herramientas de demo/regresión CLI, no
  identificadas en el diagnóstico original ni en el alcance aprobado. Siguen asumiendo 4 niveles;
  no se generalizaron.
- Ningún endpoint nuevo para "agregar/quitar" un nivel desde el dashboard — `ThresholdsForm`/
  `AccionesForm` editan los niveles que ya vienen en la config (vía `GET`), pero no hay UI para
  crear un 5º/6º nivel desde cero. Alta de niveles nuevos requiere un `PUT /config/umbrales`
  directo (curl/Postman) con el dict completo de 5-6 entradas — validado en la sección anterior.
  No estaba en el alcance aprobado agregar esa UI.
- `NIVEL_PESO`/severidad de `lib/riskDiff.ts` para el *ordenamiento de toasts de demo* sigue
  usando `nivelPeso` (ya generalizado, threadeado hasta `DemoNotificationsProvider`) — cubierto,
  a diferencia de `NIVELES_RUIDOSOS` que si tenía un gap real (ver sección de hallazgos).

## Siguiente paso

Pendiente de revisión y confirmación explícita del autor antes de commitear: aprobar/ajustar la
paleta de color, confirmar el criterio de `ALERT_NIVELES`, y correr la validación completa
(regresión offline + prueba manual en browser) en un entorno con Redis real y los artefactos de
Fase6 generados.
