# Diagnóstico: `regla_piso.nivel_minimo` vs. niveles runtime-editables (RF-13)

Rama: `analysis/regla-piso-nivel-minimo-validacion` (sin commit), sobre HEAD actual.
No toca `feature/piso-ancla-y-xai`. Diagnóstico read-only — ningún fix implementado.

## 1. Ubicación exacta de `regla_piso.nivel_minimo`

Sigue siendo **estático**, definido en `models/score_hibrido/config_score_hibrido.json`:

```json
"regla_piso": {
  "nivel_minimo": "alto",
  "condicion": "is_anomaly_iso (IsoForest, por día) OR is_anomaly_lstm_user (lstm_risk_user > percentil 95, solo cobertura completa)"
}
```

Nunca se movió a Redis/`config_store.py` (`git log --all -S"regla_piso" -- api/app/scoring/config_store.py` → 0 commits). Confirmado explícitamente por el propio código: el docstring de módulo de `config_store.py` (`api/app/scoring/config_store.py:3-6`) dice: *"`w_iso`, `vida_media_dias` y la regla de piso quedan fijos (no fueron pedidos como configurables) y se leen siempre de `config_score_hibrido.json` a través de `artifacts.config`"*.

**Carga**: una sola vez al arranque del proceso, en `_build_artifacts()` (`api/app/scoring/artifacts.py`), cacheado en el singleton módulo-level `_artifacts`. Solo se refresca con `reload_artifacts()` (RF-21, flujo de promoción de modelo — no ligado a ningún `PUT /config/*`).

**Único lugar donde se lee y usa** — `api/app/scoring/hybrid_service.py:358-362`, dentro del closure `_mutate` que corre en cada `POST /eventos`:

```python
umbrales = get_umbrales(artifacts)
nivel_sugerido = score_common.assign_nivel_con_piso(
    risk_score_hibrido, iso_result.is_anomaly, is_anomaly_lstm_user,
    thresholds=umbrales, nivel_piso=artifacts.config["regla_piso"]["nivel_minimo"],
)
```

Nótese la asimetría: `umbrales` se relee de Redis en cada evento (`get_umbrales`, con fallback al JSON si no hay override); `nivel_piso` viene siempre del JSON estático cacheado — un lado es runtime, el otro no.

`assign_nivel_con_piso` en sí (`scripts/_score_common.py:85-106`, reexportada a la API vía `artifacts.py`) no tiene conocimiento del archivo de config: recibe `nivel_piso` como parámetro plano (default `"alto"`, nunca usado en el path real porque siempre se pasa explícito desde `hybrid_service.py`).

Otros lectores encontrados solo trabajan sobre el **resultado** de la regla de piso, no sobre `nivel_minimo` en sí — `regla_piso_aplicada()` (`hybrid_service.py:124-126`, también usada en `routes.py:178-180` para `GET /score`) y `construir_motivo()` (`hybrid_service.py:134-143`), ninguna de las dos hace nada con `nivel_minimo` directamente.

## 2. ¿Existe validación cruzada contra `umbrales` vigente?

**No existe.** Confirmado por lectura directa de los tres puntos relevantes:

- `put_config_umbrales` (`api/app/scoring/routes.py:349-355`):
  ```python
  @router.put("/config/umbrales", response_model=UmbralesConfig, dependencies=[Depends(require_admin_key)])
  def put_config_umbrales(config: UmbralesConfig) -> UmbralesConfig:
      try:
          set_umbrales(config.as_dict())
      except ValueError as exc:
          raise HTTPException(status_code=400, detail=str(exc)) from exc
      return config
  ```
  Llama únicamente a `set_umbrales`. No llama `_validate_acciones`, `_validate_notif_niveles`, ni nada relacionado a `regla_piso`.

- `set_umbrales` / `_validate_umbrales` (`api/app/scoring/config_store.py:70-97`): valida cardinalidad (3-6 niveles), finitud, que el primer rango empiece en 0.0, que sean contiguos, y que el último cubra hasta ≥100.0 — **todo por posición numérica de rango, nunca por nombre de nivel**. Sin referencia a `regla_piso`/`nivel_minimo` en ningún punto.

- `_validate_acciones` / `_validate_notif_niveles` (`config_store.py:131-144`, `237-245`): mismo patrón de cross-check (`set(keys) == set(umbrales_actuales.keys())`), pero solo se invocan desde `set_acciones`/`set_notif_niveles` — es decir, desde los endpoints `PUT /config/acciones` y `PUT /config/notif_niveles` respectivamente, nunca desde `put_config_umbrales`.

Grep de `nivel_minimo`/`regla_piso` en todo `api/app/scoring/` confirma cero hits en cualquier función de validación.

## 3. Reproducción real del comportamiento

Repro aislado, ejecutado localmente contra el código actual del HEAD (`scripts/_score_common.py` real, `_validate_umbrales` replicada línea por línea desde `config_store.py` real — sin mocks que alteren el comportamiento):

**Paso 1** — simula `PUT /config/umbrales` con un set que renombra `"alto"` a `"severo"`:

```python
umbrales_sin_alto = {
    "bajo": (0.0, 40.0),
    "medio": (40.0, 70.0),
    "severo": (70.0, 90.0),
    "critico": (90.0, 100.0001),
}
_validate_umbrales(umbrales_sin_alto)  # no lanza nada
```

Resultado: **pasa sin error** → en la API real esto es un `200 OK`, config persistida en Redis.

**Paso 2** — siguiente evento con `is_anomaly_iso=True` dispara `assign_nivel_con_piso` con `nivel_piso="alto"` (el valor fijo del JSON, sin cambios):

```
Traceback (most recent call last):
  File "<string>", line 40, in <module>
  File "...\scripts\_score_common.py", line 100, in assign_nivel_con_piso
    raise ValueError(
ValueError: nivel_piso 'alto' no esta entre los niveles configurados ['bajo', 'medio', 'severo', 'critico']
```

Traceback real, capturado de la ejecución, no supuesto.

**Dónde termina ese `ValueError` en producción** — corrección importante respecto a la hipótesis inicial del pedido: **no es un 500 no controlado**. `post_evento` (`api/app/scoring/routes.py:128-146`) sí envuelve la llamada:

```python
try:
    result = process_event(evento.uid, event_dict, artifacts)
except (ValueError, KeyError) as exc:
    raise HTTPException(status_code=400, detail=f"Evento invalido: {exc}") from exc
```

Y `update_state` (`api/app/scoring/redis_state.py:494-509`, el WATCH/MULTI/EXEC que envuelve `_mutate`) solo atrapa `redis.WatchError` para reintentar — cualquier otra excepción, `ValueError` incluido, se propaga tal cual hacia arriba, sin ser absorbida por el loop de reintento.

**Consecuencia real confirmada**: `PUT /config/umbrales` devuelve `200` sin ninguna señal de que rompió algo. El primer evento subsiguiente que dispare la condición de piso (`is_anomaly_iso` o `is_anomaly_lstm_user`) para **cualquier uid** falla con:

```
HTTP 400 — "Evento invalido: nivel_piso 'alto' no esta entre los niveles configurados ['bajo', 'medio', 'severo', 'critico']"
```

Esto es peor que un 500 aislado: el mensaje dice "Evento invalido", cuando el evento es válido — la causa real es un cambio de config previo, ya confirmado con 200. El agente (PEP) recibe un 400 por un evento legítimo, y esto se repite para **todo** evento que dispare la regla de piso, para todo uid, hasta que se corrija la config — degradación silenciosa y persistente del enforcement, no un fallo puntual.

## 4. Fix propuesto (no implementado)

Mismo patrón que `_validate_acciones`/`_validate_notif_niveles`, aplicado a `set_umbrales`:

**`api/app/scoring/config_store.py`** — nueva función, junto a `_validate_umbrales`:

```python
def _validate_regla_piso(umbrales: dict[str, tuple[float, float]], nivel_minimo: str) -> None:
    """RF-13 (gap): nivel_piso ('regla_piso.nivel_minimo' en config_score_hibrido.json,
    fijo por proceso) debe seguir existiendo dentro de las keys de `umbrales` que se
    estan por persistir, o assign_nivel_con_piso explota en el proximo evento que
    dispare la condicion de piso."""
    if nivel_minimo not in umbrales:
        raise ValueError(
            f"umbrales no puede excluir el nivel de regla_piso ({nivel_minimo!r}): "
            f"niveles recibidos {sorted(umbrales.keys())}"
        )
```

**`set_umbrales`** necesita recibir `nivel_minimo` (hoy no lo recibe — requiere pasar `artifacts` o el string ya resuelto):

```python
def set_umbrales(umbrales: dict[str, tuple[float, float]], nivel_minimo_piso: str) -> None:
    _validate_umbrales(umbrales)
    _validate_regla_piso(umbrales, nivel_minimo_piso)
    get_redis_client().set(UMBRALES_REDIS_KEY, json.dumps({nivel: list(rango) for nivel, rango in umbrales.items()}))
```

**`put_config_umbrales`** (`api/app/scoring/routes.py:349-355`) — pasar el valor fijo del artifact vigente:

```python
@router.put("/config/umbrales", response_model=UmbralesConfig, dependencies=[Depends(require_admin_key)])
def put_config_umbrales(config: UmbralesConfig) -> UmbralesConfig:
    artifacts = get_artifacts()
    try:
        set_umbrales(config.as_dict(), artifacts.config["regla_piso"]["nivel_minimo"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return config
```

Efecto: el mismo `PUT /config/umbrales` sin `"alto"` pasaría a devolver `400` en el momento del cambio de config (igual criterio que el resto de RF-13), en vez de `200` seguido de una falla diferida y recurrente en `POST /eventos`.

No implementado en esta entrega — queda a decisión del autor si aplicarlo, y si además conviene relajar la asimetría de fondo (mover `nivel_minimo` a runtime-editable) en una sesión aparte, dado que hoy es una decisión consciente documentada como "fija" (`config_store.py` docstring, `CLAUDE.md` sección "Configuración: fija vs. runtime").
