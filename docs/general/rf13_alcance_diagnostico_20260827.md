# RF-13 — diagnóstico de alcance (read-only, sin implementación)

Fecha: 2026-08-27. Rama: `analysis/rf13-alcance`. Objetivo: dimensionar el esfuerzo real de
RF-13 ("permitir definir reglas de nivel→acción más allá de los 4 niveles fijos
`bajo`/`medio`/`alto`/`critico`") antes de comprometerse a un alcance concreto para la
presentación del 75%. Este documento es puramente de relevamiento: no se tocó código en ningún
archivo del repo, solo se creó este `.md`.

Metodología: dos agentes de exploración de código (read-only) barrieron `api/`, `scripts/`,
`agent/` y `frontend/src/` en paralelo, con grep de los literales `bajo`/`medio`/`alto`/`critico`
(y variantes con tilde) además de lectura completa de los archivos de negocio relevantes
(`config_store.py`, `hybrid_service.py`, `schemas.py`, `_score_common.py`, `enforcement.py`,
`schemas.ts`, `ThresholdsForm.tsx`, `AccionesForm.tsx`, `RiskBadge.tsx`, y todo lo que apareció en
el grep). Se revisaron también las 6 tablas SQL de `api/app/scoring/sql/` por CHECK/enum ligados a
niveles.

## Hallazgo principal

Existe **una sola lista canónica hardcodeada**, `NIVEL_ORDEN = ["bajo", "medio", "alto",
"critico"]`, duplicada de forma independiente en **4 lugares**:

- `api/app/scoring/config_store.py:46`
- `scripts/_score_common.py:28`
- `agent/enforcement.py:58`
- `frontend/src/types/schemas.ts:83` (equivalente TS)

Todo lo demás en el repo trata `nivel_sugerido` / claves de `umbrales` / claves de `acciones`
como strings genéricos (columnas `TEXT` sin CHECK, tipos `str | None`, dicts `Record<string, X>`).
El acoplamiento a "exactamente 4, con esos nombres" está **concentrado en un puñado de puntos
bien identificables**, no esparcido por todo el codebase — dato relevante porque cambia la
magnitud percibida del trabajo.

---

## 1. Backend — puntos de acoplamiento, por severidad

### 1.1 `api/app/scoring/schemas.py:143-160` — bloqueante más duro

```python
class UmbralesConfig(BaseModel):
    bajo: tuple[float, float]
    medio: tuple[float, float]
    alto: tuple[float, float]
    critico: tuple[float, float]
    # + as_dict() con las mismas 4 keys

class AccionesConfig(BaseModel):
    bajo: str
    medio: str
    alto: str
    critico: str
    # + as_dict() con las mismas 4 keys
```

No son `Literal`/enum — son **4 campos Pydantic nombrados**. Cualquier `PUT` con un set de keys
distinto es rechazado por FastAPI (422) antes de que corra cualquier validador propio del
proyecto. Es el punto de mayor rigidez estructural de todo el hallazgo.

`NotificacionesConfig.notif_niveles` (línea 200) es más laxo: tipado `dict[str, bool]` genérico,
solo el *valor por defecto* tiene las 4 keys hardcodeadas — el tipo en sí aceptaría otro set de
keys.

`nivel_sugerido`/`accion_id` en el resto de los schemas (`EventoScoreOut`, `UsuarioResumen`,
`HistorialScoreItem`, `EventoRecienteItem`, `ConfirmarAccionIn/Out`) son `str | None` planos — no
constrained estructuralmente.

### 1.2 `api/app/scoring/config_store.py` — `_validate_umbrales` / `_validate_acciones` / `_validate_notif_niveles`

**`_validate_umbrales` (líneas 65-83)**:

```python
def _validate_umbrales(umbrales: dict[str, tuple[float, float]]) -> None:
    if set(umbrales.keys()) != set(NIVEL_ORDEN):
        raise ValueError(f"umbrales debe tener exactamente los niveles {NIVEL_ORDEN}")
    ...
    ordered = [umbrales[nivel] for nivel in NIVEL_ORDEN]
    if ordered[0][0] != 0.0:
        raise ValueError("el umbral de 'bajo' debe empezar en 0.0")
    for low, high in ordered:
        if low >= high: raise ValueError(...)
    for (_, high), (next_low, _) in zip(ordered, ordered[1:]):
        if high != next_low: raise ValueError(...)  # sin huecos ni solapes
    if ordered[-1][1] < 100.0:
        raise ValueError("el umbral de 'critico' debe cubrir hasta >=100.0")
```

Tres puntos de hardcoding distintos: (a) `set(keys) != set(NIVEL_ORDEN)` exige conteo Y nombres
exactos; (b) `ordered = [...for nivel in NIVEL_ORDEN]` reordena por la lista fija (los dicts de
Python/JSON no garantizan el orden de `NIVEL_ORDEN`); (c) el chequeo de piso/techo (`ordered[0][0]
!= 0.0`, `ordered[-1][1] < 100.0`) es **por posición**, no por nombre — el mensaje de error nombra
"bajo"/"critico" pero el código en sí solo asume "el primero de la lista ordenada empieza en 0, el
último cubre hasta 100". El loop de contigüidad (sin huecos ni solapes) **ya es genérico para
cualquier N** — no depende de nombres ni de conteo fijo.

**`_validate_acciones` (líneas 117-124)** y **`_validate_notif_niveles` (líneas 218-223)**: un
solo punto de hardcoding cada una (`set(keys) != set(NIVEL_ORDEN)`); el resto de cada función
(validación de `accion_id` contra `ACCIONES_VALIDAS`, validación de booleanos) es genérico.

`ACCIONES_DEFAULT` (95-100) y `NOTIF_NIVELES_DEFAULT` (206) son datos por defecto con las 4 keys
literales — no lógica, solo semilla.

### 1.3 `scripts/_score_common.py` — el bucketing real ya es genérico; `regla_piso` no

`assign_nivel` (líneas 78-82) — la función que efectivamente convierte score→nivel:

```python
def assign_nivel(score: float, thresholds: dict = DEFAULT_THRESHOLDS) -> str:
    for nivel, (low, high) in thresholds.items():
        if low <= score < high:
            return nivel
    raise ValueError(...)
```

**Ya es completamente genérica** — itera sobre el dict `thresholds` que recibe en runtime (en
producción, `hybrid_service.py:283-286` le pasa siempre el `umbrales` configurado, nunca el
default del módulo). No asume nombres ni conteo.

`assign_nivel_con_piso` (líneas 85-101), en cambio:

```python
def assign_nivel_con_piso(score, is_anomaly_iso, is_anomaly_lstm_user,
                           thresholds=DEFAULT_THRESHOLDS, nivel_piso="alto"):
    nivel_base = assign_nivel(score, thresholds)
    if not (is_anomaly_iso or is_anomaly_lstm_user):
        return nivel_base
    if NIVEL_ORDEN.index(nivel_base) < NIVEL_ORDEN.index(nivel_piso):
        return nivel_piso
    return nivel_base
```

Usa `NIVEL_ORDEN.index(...)` — la lista global hardcodeada, **desacoplada del `thresholds` real
que recibió `assign_nivel`** — para comparar posiciones. Si `umbrales` alguna vez tuviera un
nombre de nivel que no está en `NIVEL_ORDEN`, esto revienta con `ValueError` de `.index()`. Este
es el punto de mayor riesgo real para el pipeline de scoring: el bucketing ya soporta N niveles
arbitrarios, pero la regla de piso no.

`nivel_piso` (`"alto"` por defecto) viene de `artifacts.config["regla_piso"]["nivel_minimo"]`,
leído de `models/score_hibrido/config_score_hibrido.json` — **no expuesto por ningún endpoint
`PUT /config/...`** hoy (confirmado: `config_store.py` no tiene setter para `regla_piso`; su
docstring dice explícitamente que quedó fijo, no pedido como configurable). Es decir, hoy
`nivel_piso` ya es una constante de negocio fija, coherente con la sección "Configuración: fija
vs. runtime" de `CLAUDE.md`.

### 1.4 `api/app/scoring/hybrid_service.py:42-47,287` — `ACCION_SUGERIDA`

```python
ACCION_SUGERIDA = {"bajo": "...", "medio": "...", "alto": "...", "critico": "..."}
...
ACCION_SUGERIDA[nivel_sugerido]  # línea 287, sin .get()/default
```

Dict de 4 keys con lookup directo — un nivel nuevo (o renombrado) produce `KeyError` en caliente,
no una degradación controlada.

### 1.5 `agent/enforcement.py:58-95` — hardcodeado, pero acotado a fallback legacy

Cuarta copia independiente de `NIVEL_ORDEN`, más `NIVEL_TERMINAR_PROCESO = "alto"` /
`NIVEL_DENEGAR_CARPETA = "critico"`, usadas solo en `_apply_nivel` — el path que se ejecuta
**únicamente si la respuesta de la API no trae `accion_id`** (degradación/compat). El path
primario (`_apply_accion`, líneas 142-156) despacha por `accion_id` (catálogo cerrado de 6
acciones), no por nombre de nivel — no toca `NIVEL_ORDEN` para nada. Prioridad baja: side-effect
de RF-13, no bloqueante.

### 1.6 Capa de persistencia — sin constraint

Revisadas las 6 tablas SQL (`001` a `006`): `nivel_sugerido` es `TEXT` plano en
`historial_scores` (línea 16), sin `CHECK`/enum Postgres. `historial_politicas` guarda los
payloads de `umbrales`/`acciones` como `JSONB` de forma opaca. **Cero constraint de nivel a nivel
de base de datos** — no hace falta ninguna migración SQL para ningún alcance.

---

## 2. Frontend — puntos de acoplamiento

### 2.1 Raíz del acoplamiento: `frontend/src/types/schemas.ts` + `types/index.ts`

- `schemas.ts:3` — `NivelSchema = z.enum(['bajo','medio','alto','critico']).nullable()`
- `schemas.ts:83` — `NIVEL_ORDEN = ['bajo','medio','alto','critico'] as const`
- `schemas.ts:85-90` — `UmbralesConfigSchema` (objeto, 4 keys fijas, cada una tupla `[low, high]`)
- `schemas.ts:133-138` — `AccionesConfigSchema` (objeto, 4 keys fijas)
- `schemas.ts:154-159` — `NotifNivelesConfigSchema` (objeto, 4 keys fijas)
- `types/index.ts:27` — `type Nivel = 'bajo' | 'medio' | 'alto' | 'critico' | null` — hereda de lo
  anterior y se propaga a **todo** el resto del frontend vía este único tipo.

`UmbralesConfigWithRulesSchema` (schemas.ts:95-120) reimplementa en el cliente la misma validación
de contigüidad que `_validate_umbrales` en el backend (el comentario del código referencia
explícitamente esa función como fuente de verdad) — duplicación consciente ya presente hoy, no
introducida por RF-13, pero a tener en cuenta: cualquier cambio de regla en backend debe
replicarse acá.

### 2.2 Forms — ya son genéricos

`ThresholdsForm.tsx` y `AccionesForm.tsx` (ambos completos) **no tienen JSX hardcodeado por
nivel** — renderizan vía `{NIVEL_ORDEN.map((nivel) => (...))}`. Si `NIVEL_ORDEN` tuviera 5 o 6
entradas, ambos forms renderizarían esas filas sin tocar una línea de JSX. Único punto puntual:
`ThresholdsForm.tsx:65` — `lowDisabled={nivel === 'bajo'}` compara contra el nombre literal en vez
de "es el primer elemento de la lista ordenada" (funcionalmente equivalente hoy, pero acoplado al
nombre, no a la posición).

`ThresholdRangeEditor.tsx:2` sí es un bloqueante propio: su prop `nivel` está tipado como unión
literal de 4 (duplicado del `Nivel` global, no lo reutiliza) — rechazaría en compile-time un 5º
nombre aunque el padre que lo invoca ya sea genérico.

### 2.3 ~9 archivos con mapas de color/ícono/label duplicados, fallback inconsistente

Mismo patrón `Record<string, X>` repetido de forma independiente (no reutilizado) en:
`RiskBadge.tsx`, `ThresholdRangeEditor.tsx`, `DemoToast.tsx`, `RecentActivityPanel.tsx`,
`UserScoreCard.tsx`, `NotificacionesForm.tsx`, `lib/riskDiff.ts`, `pages/UsersListPage.tsx`,
`hooks/useDemoEvents.ts`. Comportamiento ante un nivel no reconocido es **inconsistente entre
archivos**:

- Con fallback gracioso: `DemoToast.tsx`, `RecentActivityPanel.tsx`, `lib/riskDiff.ts` (label cae
  al string crudo).
- **Sin fallback** (rompe visualmente): `RiskBadge.tsx:27-30` — badge queda con clases
  `undefined`, sin ícono ni label. `pages/UsersListPage.tsx:18-40` (`NIVEL_PESO`) — produce `NaN`
  en el comparador de sort, rompiendo el orden de la tabla de usuarios de forma silenciosa.

`NotificacionesForm.tsx` es el único caso donde el mapa está tipado contra
`(typeof NIVEL_ORDEN)[number]` en vez de `Record<string,...>` suelto — agregar un nivel a
`NIVEL_ORDEN` sin actualizar ese mapa **falla en compilación**, no en runtime. Es el patrón más
seguro de los 9 y candidato a generalizar al resto.

### 2.4 `index.css:23-37,75-89,128-139,219-228` — capa de diseño, no solo de código

4 tríos de custom properties CSS por tema (bg/text/border para `risk-low/medium/high/critical`,
dark + light = 2 bloques), más el mapeo a utilities de Tailwind, más 3 clases de animación de
pulso demo (`bajo` deliberadamente excluido — "niveles ruidosos", ver `useDemoEvents.ts`). **No
existe ningún color definido para un 5º nivel** — este es un constraint de sistema de diseño, no
de código: agregar un nivel requiere decidir y validar un color nuevo con contraste aceptable en
ambos temas, no solo tocar una constante TS.

### 2.5 `pages/AlertsPage.tsx:15-16` — regla de negocio, no de conteo

`ALERT_NIVELES = ['alto', 'critico']` decide qué niveles generan alerta en el dashboard. Es
ortogonal al problema de "cuántos niveles hay", pero relevante: un nivel nuevo (p. ej. uno
intermedio entre `alto` y `critico`) necesita una decisión de producto explícita sobre si cuenta
como alert-worthy — no se infiere solo de agregarlo a `NIVEL_ORDEN`.

---

## 3. Comparación de alcances

### Alcance A — cantidad de niveles configurable (3 a 6), mismo patrón ordenado bajo→crítico

**Backend a tocar:**
- `schemas.py` — `UmbralesConfig`/`AccionesConfig`: de 4 campos nombrados a `dict[str, ...]`
  genérico validado por longitud/orden variable.
- `config_store.py` — los 3 validators: reemplazar `set(keys) == set(NIVEL_ORDEN)` por "coincide
  con la lista de niveles persistida en configuración" (la lista pasa a ser dato, no constante de
  módulo). El chequeo de piso/techo en `_validate_umbrales` ya es por posición — solo hay que
  dejar de nombrar literales en el mensaje de error.
- `_score_common.py` — pasar la lista ordenada como parámetro explícito a
  `assign_nivel_con_piso` (derivada del mismo origen que `thresholds`) en vez de leer el global
  `NIVEL_ORDEN`. Este es el cambio de mayor cuidado: hoy `assign_nivel` y `assign_nivel_con_piso`
  pueden desincronizarse silenciosamente si alguna vez reciben listas distintas.
- `hybrid_service.py` — `ACCION_SUGERIDA` con `.get()`/fallback, o derivarlo de configuración en
  vez de dict hardcodeado.
- `agent/enforcement.py` — baja prioridad, solo el fallback legacy.

**Frontend a tocar:**
- `types/schemas.ts` + `types/index.ts` — schemas dinámicos (`Nivel` deja de ser unión literal,
  `NIVEL_ORDEN` se deriva de la config real en vez de ser array literal).
- `ThresholdsForm.tsx`/`AccionesForm.tsx` — **sin cambios de JSX**, ya son `.map()`-based; solo el
  ajuste puntual de `nivel === 'bajo'` a "primer elemento de la lista".
- `ThresholdRangeEditor.tsx` — soltar el tipo del prop `nivel` a `string`.
- Los 9 `Record` de color/ícono — oportunidad de unificarlos en un solo lookup compartido con
  fallback consistente (hoy son 9 copias independientes con comportamiento distinto ante nivel
  desconocido; esto ya es deuda hoy, RF-13 es la ocasión natural de resolverla).
- `index.css` — definir una paleta de hasta 6 tríos de color, validada en ambos temas.

**Invasividad de esquema:** media. No rompe el contrato del evento (`agent/collectors.py`), no
toca el feature set de los modelos ML — los niveles son una capa de post-procesamiento del score,
no un input de IsolationForest/LSTM. El trabajo real es estructural pero acotado: sacar la
ordinalidad de `regla_piso` y los 2 Pydantic models del patrón "campos nombrados" al patrón "dict
validado dinámicamente".

**Riesgo sobre el pipeline de scoring:** bajo-medio. Cero cambios en IsolationForest, LSTM, decay
exponencial o `personal_baseline`. Riesgo real acotado a: (1) que `regla_piso` pierda sentido si
el `nivel_minimo` configurado no está en la lista ordenada vigente — mitigable con una validación
cruzada explícita; (2) inconsistencia visual transitoria si los 9 `Record` de color no se
deduplican antes de habilitar niveles nuevos. Validable end-to-end con
`scripts/run_regression_test.py` (offline vs. online) sin tocar su lógica.

**Esfuerzo estimado:** medio. ~5-6 archivos backend, ~12 archivos frontend (la mayoría cambios
chicos y mecánicos — reemplazar un tipo, agregar una key a un `Record` — salvo el diseño de
paleta CSS, que es el único punto genuinamente "de diseño" del alcance).

### Alcance B — reglas completamente libres (nombre arbitrario, condición arbitraria, no necesariamente ordenadas)

**Por qué es cualitativamente distinto, no solo "más grande":**

- **Rompe la premisa de `regla_piso`.** "El nivel nunca puede quedar por debajo de X" solo tiene
  sentido definido si existe un orden total garantizado entre niveles. Sin orden, `regla_piso`
  deja de tener traducción directa — habría que rediseñar el concepto desde cero (¿prioridad
  explícita entre reglas? ¿primera regla que matchea? ¿reglas que compiten por el mismo score y
  necesitan desempate?). No es extender `regla_piso`, es reemplazarlo por otra cosa.
- **Condición arbitraria implica motor de reglas real**, no solo un dict configurable: nuevo
  schema (nombre + condición + acción), validador de condiciones para detectar huecos o
  solapamientos en el dominio del score (hoy esa garantía sale gratis de la contigüidad de rangos
  ordenados; con condiciones libres hay que verificarla activamente, y con reglas superpuestas
  hay que decidir semántica de desempate), y una UI tipo builder en vez de los 2 forms actuales
  (`.map()` sobre N filas fijas ya no alcanza si las condiciones no son rangos `[low, high)`).
- **Invasividad de esquema:** alta — capa nueva de punta a punta (backend + frontend + forms +
  validación de reglas), no una generalización de lo que ya existe.
- **Riesgo sobre el pipeline de scoring:** alto. `assign_nivel`/`assign_nivel_con_piso` habría que
  reescribirlos por completo, no extenderlos — el mecanismo actual (recorrer un dict de rangos
  contiguos) deja de aplicar. `regla_piso` no tiene traducción sin una decisión de diseño nueva
  que RF-13, tal como está redactado, no pide.
- **Esfuerzo estimado:** alto — roza sobre-ingeniería para el alcance de un PFI. Choca de frente
  con la filosofía de ingeniería documentada en `CLAUDE.md`: punto 1 ("simplicidad sobre
  escalabilidad, es un prototipo de alcance PFI") y punto 5 ("no sobre-invertir en robustez
  productiva que el alcance no pide, sin decisión consciente").

---

## 4. Recomendación

**Alcance A.**

Argumentos para defender la decisión en la presentación del 75%:

1. **El bucketing real (`assign_nivel`) ya es genérico hoy** — no es una feature nueva desde cero,
   es cerrar el acoplamiento residual de un puñado de puntos concretos y ya identificados con
   `file:línea` exacto (uno solo es realmente "duro": los 2 modelos Pydantic de `schemas.py`).
   Encaja directamente con el principio 9 de `CLAUDE.md`: "extender antes que reescribir".
2. **No toca el contrato del evento** (`agent/collectors.py`), **no toca el modelo ML**, **no
   requiere migración SQL** (confirmado: cero CHECK/enum en las 6 tablas de scoring). El riesgo
   sobre el pipeline de scoring es acotado y demostrable con la única suite de test existente en
   el repo, `scripts/run_regression_test.py`, sin modificarla.
3. **RF-13, tal como está redactado, pide niveles más allá de 4 — no pide condiciones arbitrarias
   ni reglas sin orden.** Alcance B resuelve un problema distinto al planteado, a un costo
   desproporcionado, y obliga a rediseñar `regla_piso` sin evidencia ni pedido explícito para
   hacerlo.
4. **Narrativa defendible ante el evaluador**: el sistema ya separaba la capa de scoring
   (IsolationForest + LSTM + decay) de la capa de bucketing (`assign_nivel`) desde el diseño
   original — agregar niveles configurables es extender la capa de configuración runtime que ya
   existe (`umbrales`, `acciones`, ya editables vía `PUT /config/...`), no tocar los modelos ni la
   arquitectura PEP/PDP.

Alcance B queda descartado para esta entrega, no por imposibilidad técnica sino por
desproporción costo/pedido — sería el candidato natural si en el futuro apareciera un requisito
real de condiciones no contiguas o reglas con prioridad, ninguno de los cuales está planteado hoy.

---

## 5. Fuera de este documento

No se implementó ningún cambio de código. No se corrió `scripts/run_regression_test.py` (no hay
cambio que validar todavía). Este documento no reemplaza la evidencia empírica que
`CLAUDE.md` exige antes de tocar parámetros de negocio (`w_iso`, `vida_media_dias`, umbrales,
`regla_piso`) — el Alcance A recomendado no cambia ninguno de esos valores, solo la forma en que
se validan/almacenan; si en la implementación real se decide cambiar el *valor* de `nivel_minimo`
o agregar/quitar niveles con nombres nuevos, esa decisión sigue requiriendo la misma evidencia
documentada de siempre.
