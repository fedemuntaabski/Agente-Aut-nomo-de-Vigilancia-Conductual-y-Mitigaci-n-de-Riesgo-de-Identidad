# Cierre RF-24/RF-25 — umbral de aprendizaje runtime-configurable (2026-09-09)

## Objetivo de esta revisión

RF-24/RF-25 ya estaba implementado, probado por curl contra Redis/Postgres reales, y confirmado visualmente en el navegador por el autor (niveles dinámicos, `LearningProgressBadge` reflejando el umbral). Esta sesión es una **auditoría de cierre**, no una implementación nueva: confirmar consistencia de código, correr la suite de tests existente, repetir la verificación funcional en un entorno descartable, y chequear interacción con trabajo más reciente de la rama (RF-13). Todo read-only salvo que apareciera algo roto — no apareció nada roto, no se tocó código de producción.

## 1. Revisión de consistencia de código

**`api/app/scoring/config_store.py:287-311`**
```python
UMBRAL_APRENDIZAJE_REDIS_KEY = "scoring:config:umbral_aprendizaje"
UMBRAL_APRENDIZAJE_DEFAULT = 20
UMBRAL_APRENDIZAJE_MIN = 1
UMBRAL_APRENDIZAJE_MAX = 1000

def get_umbral_aprendizaje() -> int: ...
def set_umbral_aprendizaje(umbral: int) -> None:
    _validate_umbral_aprendizaje(umbral)
    ...

def _validate_umbral_aprendizaje(umbral: int) -> None:
    if not UMBRAL_APRENDIZAJE_MIN <= umbral <= UMBRAL_APRENDIZAJE_MAX:
        raise ValueError(
            f"umbral_usuario_nuevo_total_events debe estar entre {UMBRAL_APRENDIZAJE_MIN} y "
            f"{UMBRAL_APRENDIZAJE_MAX} (recibido: {umbral})"
        )
```
Confirmado: key, default=20, rango 1-1000. Fuera de rango → `ValueError` (mismo patrón que el resto de `config_store.py`, traducido a HTTP en la capa de rutas).

**`api/app/scoring/hybrid_service.py`**: `get_umbral_aprendizaje()` se lee una vez por evento dentro de `_mutate()` (~línea 231, sin cachear). Se reusa como `N_MIN` en `_peso_personal(total_events, umbral_aprendizaje)` (~líneas 98-112), que alimenta el blend de `personal_baseline` para ambos lados (iso ~315, lstm ~342). También gobierna el ablandamiento de `accion_id` a Acción 1 salvo `EVENTOS_RECURSO_SENSIBLE` (~líneas 364-369). **`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` confirmado eliminado del código vivo** — grep completo en `api/` y `frontend/src` solo encuentra el nombre en 2 comentarios históricos (`config_store.py:37`, `redis_state.py:266`, este último explicando por qué el umbral se pasa como parámetro y no se importa para evitar ciclo de imports).

**`api/app/scoring/routes.py:478-492`**
```python
@router.get("/config/aprendizaje", ..., dependencies=[Depends(require_api_key)])
def get_config_aprendizaje() -> AprendizajeConfig: ...

@router.put("/config/aprendizaje", ..., dependencies=[Depends(require_admin_key)])
def put_config_aprendizaje(config: AprendizajeConfig) -> AprendizajeConfig:
    try:
        set_umbral_aprendizaje(config.umbral_usuario_nuevo_total_events)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    ...
```
`GET` en tier dashboard (`require_api_key`), `PUT` en tier admin (`require_admin_key`) — consistente con el resto de `/config/*`. `ValueError`→400, mismo patrón que `/config/eventos`.

**`api/app/scoring/schemas.py:236-242`**
```python
class AprendizajeConfig(BaseModel):
    umbral_usuario_nuevo_total_events: int
```
**Hallazgo (no bloqueante):** sin `Field(ge=, le=)` — el rango 1-1000 no está codificado en el schema pydantic, solo en `config_store._validate_umbral_aprendizaje()`. Esto significa que un valor fuera de rango nunca produce 422 de pydantic, siempre 400 desde el `try/except` de la ruta — comportamiento correcto y probado (ver sección 3), pero la ausencia de `Field()` es una decisión de diseño ya presente en el resto del módulo (`EventosConfig` tiene el mismo patrón: rango vive en `config_store.py`, no en el schema). No es un gap aislado de RF-24/25, es el estilo establecido del archivo.

**Frontend — `AprendizajeThresholdForm.tsx` + `types/schemas.ts:184-185`**: constantes `UMBRAL_APRENDIZAJE_MIN=1` / `UMBRAL_APRENDIZAJE_MAX=1000` duplicadas manualmente (sin cliente generado desde el schema del backend) pero **consistentes** con los valores de `config_store.py` hoy. Input HTML con `min`/`max`, chequeo previo al submit con el mismo mensaje de error que el backend. El zod schema (`AprendizajeConfigSchema`) tampoco tiene `.min()/.max()` — mismo patrón "rango vive solo en el componente de formulario", replicado del lado servidor. Riesgo de drift: si mañana cambia el rango en `config_store.py` sin actualizar estas 2 constantes del frontend, no hay error de tipos ni de build que lo detecte — el servidor seguiría rechazando correctamente vía 400, solo se perdería la validación temprana del lado cliente. Riesgo de UX, no de correctness.

**Threading end-to-end confirmado limpio**: `config_store` → `hybrid_service` (write, cada evento) + `routes.get_score`/`list_usuarios` (read) → `EventoScoreOut.umbral_aprendizaje`/`UsuarioResumen.umbral_aprendizaje` → frontend zod (`schemas.ts:25,43`) → `UserScoreCard.tsx`/`UserDetailPage.tsx`/`UsersListPage.tsx` → `LearningProgressBadge.tsx` (solo renderiza `total_events/umbral`, sin lógica de negocio propia). Sin hardcode residual de `20` en ningún punto del camino de lectura.

**`redis_state.py:262-273`** — `en_aprendizaje(umbral, es_evento_sensible)` es método (no field) para que `asdict()`/`_deserialize()` lo ignoren y no rompa compatibilidad con blobs viejos en Redis; recibe el umbral como parámetro para evitar import circular con `hybrid_service.py`. Sin cambios respecto a lo documentado en el glosario.

## 2. Test suite

```
python -m pytest api/tests/ -v   → 29 passed, 0 failed (13.11s)
python -m pytest agent/tests/ -v → 37 passed, 0 failed (1.00s)
```
Ambas corridas completas, sin errores ni skips, contra el estado actual de la rama `analysis/preguntas-migracion-aws`.

**Hallazgo (no bloqueante):** ningún test en `api/tests/` menciona `umbral_aprendizaje`, `en_aprendizaje` ni `AprendizajeConfig` — la suite pytest actual (`test_drift_service.py`, `test_historial_scores_explicacion.py`, `test_hybrid_service_backdated.py`, `test_iam_providers.py`, `test_iam_service.py`, `test_reload_artifacts_endpoint.py`) no cubre RF-24/25 en absoluto. La cobertura de esta feature depende enteramente de: (a) la verificación manual por curl que el autor ya hizo al implementarla, y (b) la repetición de esa verificación en esta sesión (sección 3). No es una regresión ni algo que se rompió — es que nunca hubo un test unitario dedicado. Se señala como pendiente opcional, no como bloqueante de cierre (el propio `CLAUDE.md` establece `run_regression_test.py` como gate obligatorio solo para cambios a `hybrid_service.py`/`isoforest_service.py`/`lstm_service.py` en su lógica de scoring puro — no hay mandato de test unitario para cada endpoint de config).

`agent/tests/` no tiene ni podría tener cobertura de esto — el umbral de aprendizaje es 100% lado API/PDP, el agente no lo consume (confirmado también por diseño: es un concepto de scoring, PEP nunca decide riesgo).

## 3. Verificación funcional por curl

Entorno descartable: API local (`api/app/scoring/main.py` vía uvicorn) en puerto 8123, con `SCORING_FAKE_REDIS=1` (stand-in en memoria, sin tocar Redis real) y `SUPABASE_DB_URL` vacía (Postgres deshabilitado silenciosamente, solo falla `bootstrap_metricas_vigentes` con log de error — comportamiento documentado y best-effort, no bloqueante de arranque). `SCORING_ADMIN_KEY=test-admin-key-123`, `SCORING_API_KEY=test-api-key-123` dummy, solo para esta corrida.

| Caso | Comando | Esperado | Obtenido |
|---|---|---|---|
| a) GET default | `GET /config/aprendizaje` + api-key | 200, `umbral_usuario_nuevo_total_events: 20` | **200**, `{"umbral_usuario_nuevo_total_events":20}` ✅ |
| b) PUT en rango | `PUT /config/aprendizaje` `{50}` + admin-key | 200, persistido | **200**, `{"umbral_usuario_nuevo_total_events":50}`; re-GET confirma 50 ✅ |
| c) PUT fuera de rango | `PUT` `{0}` y `{2000}` + admin-key | 400 | **400** ambos, `"...debe estar entre 1 y 1000 (recibido: 0)"` / `"(recibido: 2000)"` ✅ |
| d) PUT sin/con key incorrecta | `PUT` `{30}` sin header / con `wrong-key` | 403 | **403** ambos, `{"detail":"Se requiere key de administrador"}` ✅ |

Extra no pedido pero observado: `GET /config/aprendizaje` sin ninguna key → **401** (`"API key inválida o ausente"`), distinto del 403 de `PUT` sin key admin — no es inconsistencia, son dos dependencias de auth distintas (`require_api_key` vs `require_admin_key`) con mensajes/códigos ya diferenciados de fábrica en `auth.py`, sin relación con RF-24/25.

Servidor de prueba apagado al terminar (puerto 8123 confirmado caído, sin procesos residuales de esta sesión).

## 4. Interacción con RF-13 (niveles configurables) y trabajo posterior de la rama

Revisado `config_store.py` completo (`UMBRALES_REDIS_KEY`, `get_umbrales`/`set_umbrales`, `_validate_umbrales`, `_validate_regla_piso`, `_validate_acciones`, `_validate_notif_niveles`) y las rutas `/config/umbrales`, `/config/acciones` en `routes.py`.

**Sin conflicto ni acoplamiento**:
- Redis keys distintas: `scoring:config:umbrales` vs `scoring:config:umbral_aprendizaje` — sin colisión ni lectura-modificación-escritura compartida.
- Validadores independientes: `_validate_umbrales`/`_validate_regla_piso` no llaman ni son llamados por `_validate_umbral_aprendizaje`, no comparten ninguna función helper.
- El cross-check de nombres de nivel que sí existe entre `umbrales`↔`acciones`↔`notif_niveles` (RF-13, "mismas keys que umbrales vigente") **no incluye** `umbral_aprendizaje` — es un escalar `int` sin relación con el concepto de "niveles" en absoluto.
- En `hybrid_service._mutate()`, `get_umbrales(artifacts)` y `get_umbral_aprendizaje()` se leen de forma independiente para propósitos distintos (el primero alimenta `assign_nivel_con_piso`, el segundo alimenta el ablandamiento de acción y `N_MIN` del blend personal) — no hay variable intermedia compartida entre ambos.

No se encontró ningún cambio posterior en la rama (RF-13 ni nada del árbol de commits recientes — `metricas_modelo`/hot-swap RF-21, resiliencia agente↔API, agent-key storage, fix de `127.0.0.1`, etc.) que toque, lea o pueda perturbar `UMBRAL_APRENDIZAJE_REDIS_KEY` o su validación. El umbral de aprendizaje permanece aislado tal como se documentó en el glosario de dominio.

## Veredicto

**RF-24 y RF-25 quedan cerrados, sin pendientes bloqueantes.**

Dos observaciones no bloqueantes quedan anotadas para quien retome el tema más adelante (no requieren acción antes de dar por cerrada esta entrega):
1. Ausencia de test unitario dedicado a `umbral_aprendizaje`/`en_aprendizaje`/`AprendizajeConfig` en `api/tests/` — cobertura depende de verificación manual (curl), repetida y confirmada en esta sesión.
2. Rango 1-1000 duplicado manualmente entre `config_store.py` (backend, fuente de verdad) y `types/schemas.ts` (frontend, UX-only) sin mecanismo de sincronización automática — hoy consistente, riesgo de drift silencioso a futuro si se edita un lado sin el otro (el servidor seguiría validando correctamente en cualquier caso).

Ningún código de producción fue modificado en esta revisión — fue puramente read-only más una corrida de tests y una verificación funcional descartable.
