# Relevamiento: hash chain verificable en `eventos_crudos`

**Tipo:** diagnóstico de solo lectura. Rama `analysis/hash-chain-eventos`. Sin cambios de código — insumo para decidir el diseño antes de implementar.

**Objetivo:** evaluar cómo agregar integridad verificable (hash chain) al historial append-only de `eventos_crudos`, de forma que se pueda detectar edición, borrado o reordenamiento de filas después del hecho.

**No cubierto por este documento** (explícitamente fuera de alcance): scoring, features, notebooks, el validador de esquema de `docs/general/relevamiento_validacion_esquema.md` (RF-validacion-esquema, cerrado), y el hallazgo sin resolver de `historial_scores` en 0 filas (tabla distinta, no investigado acá).

---

## 1. Esquema actual de `eventos_crudos`

Archivo: `api/app/scoring/sql/005_create_eventos_crudos.sql`.

```sql
CREATE TABLE IF NOT EXISTS eventos_crudos (
    id          BIGSERIAL PRIMARY KEY,
    uid         TEXT NOT NULL,
    ts          TIMESTAMPTZ NOT NULL,
    tipo_evento TEXT NOT NULL,
    payload     JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_eventos_crudos_uid ON eventos_crudos (uid);
CREATE INDEX IF NOT EXISTS idx_eventos_crudos_created_at ON eventos_crudos (created_at DESC);

ALTER TABLE eventos_crudos ENABLE ROW LEVEL SECURITY;
```

Columnas: `id` (PK, `BIGSERIAL`), `uid` (TEXT, NOT NULL), `ts` (TIMESTAMPTZ, NOT NULL — timestamp que reporta el **evento**, viene del cliente, no confiable como reloj de servidor), `tipo_evento` (TEXT, NOT NULL), `payload` (JSONB, NOT NULL — el evento crudo completo, `EventoIn.model_dump()`), `created_at` (TIMESTAMPTZ, NOT NULL, `DEFAULT now()` — timestamp de **inserción real** en Postgres).

Sin `UNIQUE` ni `CHECK` más allá de los `NOT NULL`. Índices en `uid` y `created_at DESC`. RLS habilitada sin políticas (deniega todo a `anon`/`authenticated`; la API entra como rol owner, no le afecta — mismo patrón que el resto de tablas del proyecto).

**Noción de orden real**: existen dos candidatas independientes de `ts` (que no sirve, es reportado por el cliente):
- `id` (BIGSERIAL): asignado por `nextval()` en el momento en que arranca el `INSERT`. Nota importante para diseño: el valor de secuencia se reserva al evaluar el `DEFAULT`, pero el **commit** de dos transacciones concurrentes no está garantizado en el mismo orden que sus `id` — una transacción con `id` más bajo puede commitear después que una con `id` más alto (visibilidad MVCC estándar de Postgres bajo concurrencia). Para volúmenes bajos y sin lock explícito esto es un caso borde raro, pero relevante si el hash chain se basa en "el `id` inmediatamente anterior" sin más cuidado.
- `created_at` (`DEFAULT now()`): timestamp de servidor, más alineado a "cuándo entró realmente la fila", pero no es un campo con constraint de unicidad ni de monotonía garantizada bit a bit (dos inserts en la misma transacción/momento pueden compartir el mismo `now()` si Postgres cachea el valor por transacción — comportamiento estándar de `now()`).

Ninguna de las otras 5 tablas append-only del proyecto (`historial_scores`, `historial_politicas`, `historial_reentrenamientos`, `drift_alerts`, `metricas_modelo`) tiene columna de hash/checksum ni mecanismo de encadenamiento. No hay precedente interno que replicar — este sería el primer caso en el repo.

No existe ORM/modelo Python que espeje esta tabla: `history_store.py` usa SQLAlchemy Core (`text()` + raw SQL) exclusivamente, sin `declarative_base` ni dataclasses de esquema.

---

## 2. Camino de escritura real

Función: `write_evento_crudo(uid, ts, tipo_evento, payload)` — `api/app/scoring/history_store.py:370-391`.

```python
def write_evento_crudo(uid: str, ts: datetime, tipo_evento: str, payload: dict) -> None:
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload)
                    VALUES (:uid, :ts, :tipo_evento, :payload)
                """),
                {"uid": uid, "ts": ts, "tipo_evento": tipo_evento, "payload": json.dumps(payload)},
            )
    except Exception:
        logger.exception("No se pudo persistir eventos_crudos uid=%r tipo_evento=%r", uid, tipo_evento)
```

Puntos clave:

- **INSERT simple**, una fila, sin `RETURNING`, sin `ON CONFLICT`. Cada llamada abre una conexión del pool vía `engine.begin()` (auto-commit/rollback al cerrar el `with`), no hay conexión/sesión persistente por request.
- **Invocación incondicional**: llamada desde `hybrid_service.process_event()` (`hybrid_service.py:382`) en **todos** los eventos de `POST /eventos`, sin condición.
- **Fuera de la sección protegida de Redis**: corre **después** de que `update_state(uid, _mutate)` completa su ciclo WATCH/MULTI/EXEC (línea 370, antes de la línea 382). Esto significa que la escritura a Postgres **no hereda ninguna protección** de esa sección — el lock optimista de Redis protege el estado de scoring, no la tabla de historial crudo.
- **Pool de conexiones**: `create_engine(SUPABASE_DB_URL, pool_size=2, max_overflow=3, pool_pre_ping=True, connect_args={"connect_timeout": 3})` — máximo 5 conexiones simultáneas por proceso.
- **Un solo proceso**: todos los comandos de arranque documentados (`README.md`, `Dockerfile.api`, `DEMO.md`) usan `uvicorn app.scoring.main:app --port 8001` sin `--workers` — un único proceso Python, sin multiprocessing.
- **Concurrencia real sí existe**: aunque es un solo proceso, `POST /eventos` es un endpoint sync corrido en threadpool de FastAPI, y hay benchmarks documentados (`docs/api/dependencias_upstash_supabase.md`) con hasta 30 requests / 15 workers concurrentes contra la API — múltiples agentes/uids pegando en paralelo es un escenario real, no hipotético.
- **Manejo de errores**: `try/except Exception` genérico que traga toda excepción y solo loguea (`logger.exception`) — best-effort documentado, Postgres caído no debe tumbar `POST /eventos`.

**Conclusión para el diseño del hash chain**: cualquier esquema que necesite "leer el hash de la fila anterior, calcular el hash nuevo, insertar" en dos pasos separados desde Python tiene una condición de carrera real (TOCTOU) bajo concurrencia — ya sea para el mismo uid (cadena por-uid) o entre cualquier par de eventos (cadena global). Esto no es un caso borde teórico dado el volumen de concurrencia ya medido en el proyecto.

---

## 3. Alcance de la cadena: global vs. por-uid

### Cadena global (una sola cadena para toda la tabla)

- **Garantiza**: detecta borrado, edición o reordenamiento de **cualquier** fila, sin importar el uid. Es la garantía más fuerte posible sobre la tabla completa.
- **Costo**: cada INSERT necesita conocer el último hash de la tabla entera antes de escribir — bajo concurrencia real (confirmado en punto 2), esto exige serializar **todos** los inserts entre sí, sin importar de qué uid sean. Con un pool de 5 conexiones y múltiples agentes concurrentes, esto convierte cada escritura a `eventos_crudos` en un punto de contención único para todo el sistema.
- **Encaje con la arquitectura actual**: pobre — no hay ningún mecanismo existente en el proyecto que serialice escrituras cross-uid (el WATCH/MULTI/EXEC de Redis es por-uid, ver `redis_state.py`).

### Cadena por-uid (una cadena independiente por usuario)

- **Garantiza**: detecta borrado, edición o reordenamiento dentro del historial de un mismo uid. **No** detecta reordenamiento entre eventos de uids distintos — pero esa noción de orden no tiene significado de negocio real hoy (no hay ninguna decisión que dependa de "el evento del uid A pasó antes que el del uid B").
- **Costo**: el lock necesario es solo por-uid — mismo grano que el patrón WATCH/MULTI/EXEC que Redis ya usa para el estado de scoring (`redis_state.py`, `update_state`). Bajo contención esperable: dos eventos del mismo uid en simultáneo son mucho menos frecuentes que dos eventos de uids distintos en simultáneo.
- **Encaje con la arquitectura actual**: bueno — es la misma granularidad de aislamiento que el resto del sistema ya asume (`agent/` representa "un agente = un uid = un endpoint", CLAUDE.md, sección "Supuestos de diseño").

### Recomendación

**Cadena por-uid.** Da la garantía relevante para el caso de uso real (¿se alteró el historial de este usuario después de guardado?) con una granularidad de lock que ya es un patrón conocido en el proyecto, y evita convertir la tabla en un cuello de botella global. Es la opción más alineada con "simplicidad sobre escalabilidad" y "no sobre-invertir sin evidencia" (filosofía de ingeniería, CLAUDE.md, ítems 1 y 5). Requiere de todos modos decisión explícita del autor antes de implementar — no es una constante de negocio como `w_iso`, pero cambia el modelo de amenaza que el sistema puede afirmar cubrir, y eso vale documentarlo con la misma vara de transparencia que el resto del proyecto.

### Concurrencia — mecanismo necesario en cualquiera de los dos casos

Sin mecanismo explícito, "leer último hash + insertar" tiene carrera. Opciones evaluadas (ninguna implementada, solo mapeadas):

1. **`pg_advisory_xact_lock(hashtext(uid))`** al inicio de la transacción de insert (por-uid) o un lock fijo (global). Se libera automáticamente al terminar la transacción — encaja natural con `engine.begin()`, que ya delimita una transacción por request.
2. **Trigger `BEFORE INSERT`** en plpgsql: toma el lock (mismo mecanismo que 1), lee el último hash para `NEW.uid` (o global), calcula `NEW.row_hash`, todo dentro de la misma sentencia de INSERT — sin round-trip adicional desde Python. Nota técnica: en un trigger `BEFORE INSERT`, `NEW.id` (secuencia) y `NEW.created_at` (`DEFAULT now()`) ya están resueltos antes de que el trigger corra, así que están disponibles para incluir en el hash sin necesidad de una segunda consulta.
3. **`SELECT ... FOR UPDATE`** sobre la última fila del uid antes de insertar: funciona, pero requiere manejar el caso "primera fila del uid" (nada que lockear) y es más verboso desde Python puro que un trigger.

El trigger (opción 2) es el que mejor encaja con el estilo ya usado en `history_store.py` (raw SQL, sin ORM) y mantiene toda la lógica de integridad colocada junto al esquema, no dispersa en el código Python.

---

## 4. Qué hashear

**Contenido propuesto**: `sha256(uid || ts || tipo_evento || payload_canónico || prev_hash)`.

**Hallazgo relevante sobre `payload`**: el INSERT hace `json.dumps(payload)` plano en Python, **sin** `sort_keys=True` — en principio, esto podría parecer un problema de serialización no determinística (dos runs con el mismo contenido pero distinto orden de keys del dict Python producirían JSON-texto distinto). Sin embargo, la columna es **JSONB**, no JSON: Postgres normaliza el orden de las keys de objeto y el whitespace al almacenar un valor en una columna JSONB. Esto significa que `payload::text` leído de vuelta desde la columna es determinístico independientemente de cómo se serializó el JSON al insertar — **el problema que motivó la pregunta ya está mitigado por el tipo de columna**, siempre que el hash se calcule sobre `payload::text` (evaluado del lado SQL, ya sea en el trigger o en una query), no sobre el `json.dumps(payload)` original de Python.

**Pendiente antes de implementar** (no ejecutado en este diagnóstico de solo lectura): un smoke test barato — insertar el mismo contenido lógico con dos órdenes de keys distintos en el dict Python, comparar `payload::text` de ambas filas, confirmar que son bit-idénticos. Riesgo bajo, pero vale la verificación directa antes de apoyar el diseño del hash sobre ese supuesto.

**Columnas a incluir, evaluación**:
- `uid`, `ts`, `tipo_evento`, `payload`: núcleo del contenido, deberían entrar siempre.
- `id`, `created_at`: server-controlled (PK autoincremental y `DEFAULT now()`), no llegan del cliente — el riesgo de que alguien falsifique específicamente estas dos columnas sin tocar el resto de la fila es bajo, pero incluirlas es prácticamente gratis en un trigger `BEFORE INSERT` (ya están resueltas antes de que el trigger corra, ver punto 3). Decisión de trade-off a tomar con el autor, no una obligación técnica de ningún lado.
- `prev_hash`: obligatorio — es lo que hace que sea una cadena y no hashes independientes por fila.

---

## 5. Filas preexistentes (backfill)

**Corrección a un dato de memoria de sesión previa**: se mencionaba ">10k filas en algún momento" — no encontré ningún documento que respalde esa cifra. La cifra real y más reciente, confirmada de forma consistente en `docs/general/diagnostico_estado_real_20260825.md`, `docs/general/rf20_rf21_corrida_automatica_real_20260825.md` y `docs/general/backlog_viejo_20260827.md` (todas vía `COUNT(*) FROM eventos_crudos`), es **30 filas**, sin drift detectado desde el 25/08. Esto cambia sustancialmente la evaluación de qué tan costoso es un backfill retroactivo — de "posiblemente inviable a escala" a "trivial".

Dos opciones evaluadas, sin aplicar ninguna:

### Opción A — cadena arranca desde el deploy, filas viejas quedan fuera

Las filas existentes quedan con columnas de hash `NULL` (no verificables). La primera fila nueva después del deploy usa un hash "génesis" fijo como `prev_hash` (constante conocida, ej. 64 ceros). Simple de implementar, cero riesgo sobre datos existentes. Contra: con el volumen real de 30 filas, esto deja el **100% del historial actual** permanentemente fuera de cualquier cobertura de integridad — no es una limitación menor dado que la tabla completa cabe hoy en esta categoría.

### Opción B — backfill retroactivo completo

Con 30 filas, recorrer por `id ASC`, calcular la cadena completa en un script/migración de una sola corrida: fila 1 usa el hash génesis como `prev_hash`, cada fila siguiente encadena con el hash recién calculado de la anterior. Da cobertura completa desde la fila 1 en adelante.

**Limitación inherente a cualquier retrofit** (no es una debilidad específica de la opción B, aplica a cualquier hash chain agregado después del hecho): no prueba que esas filas no hayan sido alteradas **antes** de correr el backfill — un hash chain solo puede garantizar integridad a partir del momento en que existe. Lo que sí logra la opción B, a diferencia de A, es que **a partir de ahora** cualquier edición futura sobre esas 30 filas viejas también quede detectada, cosa que con la opción A nunca sucedería (esas filas quedan para siempre fuera del mecanismo).

**Recomendación**: dado el volumen real (30 filas, no miles), la opción B es esencialmente gratis en costo de implementación y da cobertura completa. Recomiendo backfill retroactivo salvo que el autor prefiera explícitamente marcar el historial pre-feature como "no verificable" por alguna razón no técnica (ej. señalar honestamente en la demo que la garantía solo aplica desde una fecha determinada).

---

## 6. Viabilidad de verificación end-to-end

Con 30 filas actuales y sin mecanismo de retención/poda en esta tabla (deuda conocida, documentada en CLAUDE.md — la tabla crece sin límite), un recorrido completo O(n) que recalcule cada hash y lo compare contra el almacenado es trivial en costo computacional — del orden de milisegundos incluso si la tabla creciera a varios miles de filas para efectos de una demo académica. **No se justifica verificación incremental o por checkpoint en este momento** — sería una complejidad no respaldada por el volumen real del proyecto (mismo criterio de "no sobre-invertir sin evidencia" aplicado en el resto del sistema).

**Forma recomendada**: un script (`scripts/verify_hash_chain.py`, mismo patrón que `scripts/run_regression_test.py`), no un endpoint nuevo en la API. Es una herramienta de auditoría/diagnóstico, no una decisión de negocio en tiempo real — encaja mejor con el rol que `scripts/` ya cumple en el proyecto (pipeline offline + herramientas de demo/regresión) que con agregar superficie nueva a la API. Si más adelante el dashboard necesita mostrar el estado de integridad de forma visible, se puede promover a un endpoint de solo lectura tipo `GET /config/eventos-integridad` (mismo tier de auth que `/config/drift-alerts` o `/config/auditoria`, `require_api_key`) — pero esa es una decisión aparte, no necesaria para que el mecanismo de integridad en sí funcione.

---

## Resumen de recomendaciones (para decidir, no aplicado)

| Punto | Recomendación |
|---|---|
| Alcance de la cadena | Por-uid, no global |
| Concurrencia | Trigger `BEFORE INSERT` en plpgsql + `pg_advisory_xact_lock` |
| Contenido del hash | `uid, ts, tipo_evento, payload::text (JSONB canónico), prev_hash` — evaluar sumar `id`/`created_at` |
| Filas preexistentes | Backfill retroactivo completo (opción B) — volumen real es 30 filas, no >10k |
| Verificación | Script en `scripts/`, no endpoint nuevo — recorrido completo, sin necesidad de incremental |

Ningún punto de esta tabla está aplicado — es insumo para la sesión de implementación, sujeto a confirmación del autor antes de escribir código (cambio de parámetro de integridad de una tabla productiva, mismo criterio de "pedir confirmación antes de avanzar" que el resto del proyecto aplica a cambios de esta naturaleza).
