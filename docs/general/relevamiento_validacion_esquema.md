# Relevamiento: validación de esquema en POST /eventos

Diagnóstico solo-lectura, 2026-08-28, rama `analysis/rf-validacion-esquema`. Sin cambios de código. Alcance: validación Pydantic del body de `POST /eventos` (`EventoIn`, `api/app/scoring/schemas.py:14-54`) y límite de tamaño de body. No cubre scoring, features, Fase1-6, notebooks.

Modelo: Pydantic v2 (`pydantic==2.4.2`, `api/requirements.txt`).

## 1. Campo por campo

| campo | tipo | req/opt | constraint | gap |
|---|---|---|---|---|
| `id` | `int` | requerido | ninguno | sin `Field(ge=0)` — negativo o cero pasa validación |
| `time` | `str` | requerido | `@field_validator("time")` (`schemas.py:25-33`), valida ISO8601 parseable vía `datetime.fromisoformat` | **sin rango** — año `0001` o `9999` es ISO8601 válido, pasa sin chequeo de pasado/futuro razonable |
| `uid` | `str` | requerido | `Field(min_length=1)` + `@field_validator("uid")` (`schemas.py:35-46`): strip, rechaza vacío, rechaza `\n\r\t`, rechaza prefijos/sufijos reservados (`config:`, `dedup:`, `:eventos`, `:notif_cooldown`) | ninguno relevante — es el campo mejor validado del modelo |
| `uidType` | `str` | requerido | `Field(min_length=1)` + validator compartido (`schemas.py:48-54`): strip, rechaza vacío | ninguno relevante |
| `type` | `str` | requerido | mismo validator que `uidType` | ninguno relevante |
| `params` | `dict` | opcional (`default_factory=dict`) | ninguno | **sin schema interno** — cualquier JSON válido como valor, cualquier profundidad/tamaño, ningún tipo forzado en sus claves |
| `location` | `dict \| None` | opcional (`None`) | ninguno | sin schema interno, mismo gap que `params` |
| `role` | `str \| None` | opcional (`None`) | ninguno | bajo impacto, no se usa en scoring hoy |
| `isLocalIP` | `bool \| None` | opcional (`None`) | ninguno | Pydantic v2 lax mode coerciona `0`/`1`/`"true"`/`"false"` a bool — impacto bajo, comportamiento estándar del framework |

## 2. Cuatro casos concretos

1. **`uid` enviado como número** (ej. `"uid": 123`) → **422 automático**. Pydantic v2 en modo lax no coerciona `int`→`str` (solo permite conversiones "seguras" en la dirección opuesta, como string numérico a int); falla en el nivel de schema antes de correr el validador custom.
2. **`time` inválido o con fecha absurda**:
   - Formato no parseable (ej. `"ayer"`, `"32/13/2026"`) → **422**, el validador custom levanta `ValueError` → Pydantic lo traduce a 422.
   - Formato válido pero fuera de rango razonable (ej. `"0001-01-01T00:00:00Z"` o `"9999-12-31T23:59:59Z"`) → **pasa validación**. No hay bound check en el validador ni downstream: `parse_event_time` (`api/app/scoring/features.py:37-38`) re-parsea el mismo string sin chequear rango, y no hay guard de este tipo en `hybrid_service.py`. Un evento así entra al pipeline de decay/cierre de día con timestamp sin sanear (riesgo ya señalado en general por los huecos de eventos tardíos documentados para RF-19/resiliencia, pero el enforcement de rango en sí nunca se agregó).
3. **Campo requerido faltante**: `id`, `time`, `uid`, `uidType`, `type` no tienen default y no son `Optional` → **422 automático** en cualquiera de los cinco. `params`, `location`, `role`, `isLocalIP` tienen default/son opcionales, correcto según el resto del sistema (solo `type`, `time` y `location.countryCode` se leen para features — ver punto siguiente).
4. **Valor fuera de rango razonable**: `id` negativo o cero → **pasa validación**, no hay `Field(ge=...)`. Dentro de `params` (dict sin schema), cualquier valor numérico anidado (hipotético, no existe hoy un campo de ese tipo en el contrato) tampoco tiene ninguna cota — no hay schema que lo alcance.

## 3. Flujo post-validación

`routes.py:117-135` (`post_evento`) → `evento.model_dump()` → hash para dedup → `process_event(uid, event_dict, artifacts)` (`hybrid_service.py:177-395`). Dentro de `_mutate`, solo se leen `event["type"]`, `event["time"]` y `event.get("location", {}).get("countryCode")` para derivar features (`features.py:31-38,59-98`, `isoforest_service.py:48-59`) — `params` nunca se usa en scoring hoy, así que el gap de schema interno en `params` es bajo riesgo inmediato de negocio, pero sigue sin cota.

Independientemente del resultado de scoring, `write_evento_crudo(uid, event_time, event["type"], event)` (`hybrid_service.py:382`) siempre persiste el dict crudo completo (`json.dumps`, `history_store.py:370-391`) en `eventos_crudos.payload` (JSONB) — `params`/`location` van tal cual llegaron, sin ninguna validación adicional más allá de lo que ya impuso `EventoIn`.

## 4. Límite de tamaño de body

**No configurado en ningún lado.**

- `api/app/scoring/main.py` (`create_scoring_app`, ~línea 95-110): único middleware agregado es `CORSMiddleware` (línea 103-108). Sin middleware propio de `Content-Length` ni límite de tamaño.
- FastAPI/Starlette no exponen un kwarg nativo para límite de body en la instanciación de la app (líneas 96-101: solo `title`, `description`, `version`, `lifespan`).
- Sin flags de uvicorn relacionados en ningún invocación del repo (README.md:223, `docker_config/Dockerfile.api:10`, DEMO.md:54): todas usan solo `--host`/`--port`/`--reload`. Nota: `--limit-max-requests` de uvicorn es "cantidad de requests antes de reiniciar worker", no límite de tamaño de body — no existe flag de uvicorn para eso.
- Sin reverse proxy en el repo (sin `nginx.conf` ni servicio de proxy en `docker_config/docker-compose.yml`).
- Versiones ancladas: `fastapi==0.104.1`, `uvicorn[standard]==0.24.0` (`api/requirements.txt`). Comportamiento real con estos defaults: sin límite de tamaño de body a nivel framework — el body se lee sin cota, acotado únicamente por memoria/OS.

Este hallazgo ya había salido suelto en `docs/general/diagnostico_idempotencia_api.md:117` (sección "6. Riesgos adicionales encontrados"):

> "Sin límite de tamaño de body configurado — grep por límites de content-length/`max_content_length` en `api/` sin resultados. `params: dict` es arbitrario y sin cota; no hay protección explícita contra un body inusualmente grande."

Este documento lo confirma de forma independiente (mismo grep, mismo resultado) y agrega el detalle de versiones/ausencia de flags de uvicorn/ausencia de proxy que esa mención no cubría. No lo contradice.

## 5. Recomendación priorizada (para el fix real, fuera de este diagnóstico)

1. **Alto** — rango razonable en `time`: acotar contra reloj actual con tolerancia (no futuro más allá de X minutos/horas, no anterior a una fecha piso del sistema). Evita que un timestamp absurdo distorsione decay/cierre de día. Requiere decidir la tolerancia con el autor — no hay evidencia empírica hoy de cuál es razonable.
2. **Alto** — límite de tamaño de body: middleware simple chequeando `Content-Length` (o límite a nivel de proxy si en algún momento se agrega uno). Mitiga un `params` gigante consumiendo memoria/Postgres sin cota.
3. **Medio** — `Field(ge=0)` en `id` si tiene semántica de identificador positivo. Confirmar con el autor si `id` se usa downstream con algún supuesto de signo antes de asumir — hoy no se usa en scoring, solo se persiste.
4. **Bajo** — schema explícito (o al menos constraint de tamaño/tipo genérico) para `params`/`location`. Hoy no participan del scoring, así que no es urgente; si en el futuro se incorporan a features, sí pasa a ser prioridad alta.

Ningún cambio de este punto 5 fue aplicado — es solo insumo para decidir el fix real en una sesión aparte, con evidencia/confirmación del autor donde corresponda (regla general del proyecto: cambios a parámetros de negocio requieren evidencia documentada, no intuición).
