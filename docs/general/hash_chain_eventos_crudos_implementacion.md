# Implementación: hash chain verificable en `eventos_crudos`

**Tipo:** sesión de implementación. Rama `feature/hash-chain-eventos-crudos` (creada desde
`analysis/hash-chain-eventos`), sin commit — pendiente del autor. Aplica el diseño ya decidido en
`docs/general/relevamiento_hash_chain.md` (diagnóstico de solo lectura previo, mismo repo).

**Decisiones confirmadas con el autor antes de implementar** (ver sesión, `AskUserQuestion`):
- Delimitador `|` entre campos hasheados (no concatenación pura literal del encargo original) —
  cierra la ambigüedad teórica de límites de campo entre valores adyacentes, costo cero.
- Uid de prueba (`smoketest-hashchain-1787926620`) se deja en la tabla real, documentado acá —
  no se borra.

---

## 1. Smoke test de determinismo JSONB

Script: `scripts/smoketest_jsonb_determinism.py`. Corrido primero, antes de escribir cualquier
SQL, contra Supabase real, dentro de una transacción que solo hace `rollback()` (no persiste
nada en `eventos_crudos`).

Insertó el mismo contenido lógico de payload con dos órdenes de keys distintos en el dict Python:

```python
payload_a = {"path": "C:/demo/x.txt", "process": "notepad.exe", "z": 1, "a": 2}
payload_b = {"a": 2, "z": 1, "process": "notepad.exe", "path": "C:/demo/x.txt"}
```

Resultado — `payload::text` leído de vuelta de la columna JSONB:

```
orden A: {"a": 2, "z": 1, "path": "C:/demo/x.txt", "process": "notepad.exe"}
orden B: {"a": 2, "z": 1, "path": "C:/demo/x.txt", "process": "notepad.exe"}
```

**OK — bit-idéntico.** Confirma el supuesto del diagnóstico previo: Postgres normaliza el orden
de keys de un valor JSONB al almacenarlo, así que hashear `payload::text` (columna, calculado del
lado SQL) es determinístico independientemente de cómo se serializó el `json.dumps` en Python.
El resto del plan se construyó sobre este resultado.

---

## 2. Migración final

Archivo: `api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql` (contenido completo, ya
aplicado contra Supabase real):

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

ALTER TABLE eventos_crudos
    ADD COLUMN IF NOT EXISTS row_hash  TEXT,
    ADD COLUMN IF NOT EXISTS prev_hash TEXT;

CREATE INDEX IF NOT EXISTS idx_eventos_crudos_uid_id ON eventos_crudos (uid, id);

CREATE OR REPLACE FUNCTION eventos_crudos_hash_chain() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_prev_hash TEXT;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext(NEW.uid));

    SELECT row_hash INTO v_prev_hash
    FROM eventos_crudos
    WHERE uid = NEW.uid
    ORDER BY id DESC
    LIMIT 1;

    IF v_prev_hash IS NULL THEN
        v_prev_hash := repeat('0', 64);
    END IF;

    NEW.prev_hash := v_prev_hash;
    NEW.row_hash := encode(
        digest(
            concat_ws('|', NEW.id::text, NEW.created_at::text, NEW.uid, NEW.ts::text,
                      NEW.tipo_evento, NEW.payload::text, v_prev_hash),
            'sha256'
        ),
        'hex'
    );

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_eventos_crudos_hash_chain
    BEFORE INSERT ON eventos_crudos
    FOR EACH ROW
    EXECUTE FUNCTION eventos_crudos_hash_chain();
```

Comentario de cabecera completo (racionalización, alcance, decisiones) en el archivo mismo —
mismo estilo narrativo que `001`-`006`. Primer trigger/función plpgsql del repo (confirmado por
grep antes de implementar: cero coincidencias en `api/app/scoring/sql/`).

**Contenido hasheado, final:** `sha256(id | created_at | uid | ts | tipo_evento | payload::text |
prev_hash)`, campos unidos con `concat_ws('|', ...)`. Preserva el orden literal del encargo para
`uid, ts, tipo_evento, payload, prev_hash` y antepone `id`/`created_at` (server-controlled,
prácticamente gratis en un trigger `BEFORE INSERT`, ya resueltos antes de que corra el trigger).

**Cero cambios en `history_store.py`**: `write_evento_crudo()` no fue tocado. El trigger fija
`NEW.row_hash`/`NEW.prev_hash` sin que el INSERT de Python los mencione — confirmado en la corrida
real (ver secciones 4 y 5).

---

## 3. Backfill

Script: `scripts/backfill_hash_chain.py`. Corrido una vez, inmediatamente después de aplicar la
migración (mismo sitting, sin ventana de tráfico real de por medio — ver nota de riesgo
operativo al final).

**Hallazgo no previsto**: el volumen real al momento de esta sesión es **183 filas en 13 uids**,
no las 30 filas confirmadas en el diagnóstico previo (`docs/general/relevamiento_hash_chain.md`,
sección 5, con cifra corroborada en tres documentos hasta el 25/08). La tabla creció entre esa
fecha y esta sesión — coherente con `write_evento_crudo()` corriendo incondicionalmente en cada
`POST /eventos` real desde entonces. No cambia la evaluación de viabilidad (sigue siendo
trivial en costo computacional, ver sección 6 del diagnóstico), solo el número documentado.

Filas por uid y hash final de cada cadena:

| uid | filas | hash final |
|---|---|---|
| `big-maroon-lynx-radiocontroller` | 3 | `c59d22b5770ddac9f74bc3435402b00c9254653530636e26f846eab4c61095af`¹ |
| `digital-harlequin-possum-procuratorfiscal` | 24 | `5b2a48807e03ba146cd0fff1bf20eccf4cd220a950b1620d12fdff65a2862ba7`¹ |
| `test_rf24_verificacion` | 2 | `8d47b09962ef0abe31b8e65e42387ed4e3f787acd9ae273eee075e39222d1ca7`¹ |
| `test-buffer-uid` | 1 | `49edeae5bba1e549973829730c3938f9505629882cf84459bbe9076fb6fcda7e`¹ |
| `test-dedup-uid` | 2 | `85e7486b3cac22456f8256da74daa5fdeb43e48e618985c707ef122d24c85d24`¹ |
| `test-hybrid-backdated-uid` | 6 | `6880ec6dd84c420e406263fde21ef376a383164ba73c9737a5a61c08b73944dd`¹ |
| `test-rf13-default-uid` | 1 | `c2a4ef2497da6c6941469658cadd9aa15f7d2238a7cc1168668d0fe0bbe5db1d`¹ |
| `test-rf13-uid` | 1 | `fe3ac773d3116dd0f9cd0866196b19eed95a642f5bbb38b44f3b4bdac8b16a5c`¹ |
| `test-uid-1` | 1 | `929c5edfbffec56d166d4b692b019bb1e29f7941f8d403059b5c5bdfa60b6609`¹ |
| `xai-test-completa` | 100 | `9b9b796ce9c019048e783e870d9f0974d3dab18e8b59ec6fd72a98bce066c7a6`¹ |
| `xai-test-parcial` | 2 | `efa774e25bf1fa0f84c7907fd3b090961a2926fe0a3e93d08409ebbcaa0a3f46`¹ |
| `xai-test-piso` | 10 | `b598324cba65d074201cb0dc283fd54abc73b0f55431c977965a9848cd248823`¹ |
| `xai-test-piso-burst` | 30 | `5bea2a49c3e59da3a7c28b30d9b60919026e40481b4a768888a77dc04b8d6de7`¹ |

¹ Cada hash es de 64 caracteres hex (`hashlib.sha256(...).hexdigest()` / `digest(...,'sha256')`
+ `encode(...,'hex')`) — verificado programáticamente durante la sesión (el copy/paste visual de
una cadena de 64 hex se presta a error de conteo, no se confió en inspección a ojo en ningún
punto de la implementación).

Total: **183 filas actualizadas en 13 uids**. Idempotente por diseño (recompute completo desde
génesis en cada corrida) — no se re-corrió dos veces en esta sesión porque no hizo falta
(verify dio OK a la primera), pero la propiedad se sostiene por construcción del algoritmo, sin
estado incremental.

---

## 4. Verificación — antes del evento de prueba

Script: `scripts/verify_hash_chain.py`, corrido inmediatamente después del backfill.

```
[OK] big-maroon-lynx-radiocontroller
[OK] digital-harlequin-possum-procuratorfiscal
[OK] test_rf24_verificacion
[OK] test-buffer-uid
[OK] test-dedup-uid
[OK] test-hybrid-backdated-uid
[OK] test-rf13-default-uid
[OK] test-rf13-uid
[OK] test-uid-1
[OK] xai-test-completa
[OK] xai-test-parcial
[OK] xai-test-piso
[OK] xai-test-piso-burst

Verificacion OK: cadena hash intacta en los 13 uid(s).
```

**100% OK**, 0 discrepancias.

---

## 5. Evento de prueba real y verificación posterior

Insertado vía `INSERT` SQL directo contra Supabase real (equivalente a lo que hace
`write_evento_crudo()` — se optó por esta vía en vez de levantar un servidor local, porque el
objetivo era probar el trigger, no el endpoint, y el trigger es transparente a cómo llega el
INSERT):

- uid: `smoketest-hashchain-1787926620` (patrón `smoketest-<caso>-<epoch>` confirmado del repo).
- Confirmado **antes** del insert: sin fila previa para ese uid (`row_hash` de la última fila =
  `None`, uid nuevo).
- Fila resultante: `id=187`, `prev_hash` = 64 ceros (génesis, correcto — uid nuevo, sin fila
  anterior), `row_hash` calculado por el trigger.

Verificación corrida de nuevo, con el evento de prueba ya insertado:

```
[OK] big-maroon-lynx-radiocontroller
[OK] digital-harlequin-possum-procuratorfiscal
[OK] smoketest-hashchain-1787926620
[OK] test_rf24_verificacion
[OK] test-buffer-uid
[OK] test-dedup-uid
[OK] test-hybrid-backdated-uid
[OK] test-rf13-default-uid
[OK] test-rf13-uid
[OK] test-uid-1
[OK] xai-test-completa
[OK] xai-test-parcial
[OK] xai-test-piso
[OK] xai-test-piso-burst

Verificacion OK: cadena hash intacta en los 14 uid(s).
```

**100% OK**, 0 discrepancias, incluyendo el uid nuevo. Confirma que el algoritmo del trigger
(SQL, `digest()`/`concat_ws()`) y el algoritmo de `verify_hash_chain.py` (Python,
`hashlib.sha256`) producen exactamente el mismo resultado sobre la misma fila real.

**Uid de prueba dejado en la tabla, sin borrar** (decisión confirmada con el autor durante esta
sesión) — evidencia de la corrida real, 1 fila en `eventos_crudos`, uid
`smoketest-hashchain-1787926620`.

---

## 6. Hallazgos no previstos

1. **Volumen real (183 filas / 13 uids) muy por encima del documentado en el diagnóstico previo
   (30 filas)** — ver sección 3. No afecta la viabilidad del enfoque, sí desactualiza esa cifra
   en `docs/general/relevamiento_hash_chain.md` si se lee de nuevo más adelante (ese documento no
   se modificó en esta sesión, sigue reflejando el estado al 25/08).
2. Casi todos los uids capturados son `test-*`/`xai-test-*` — datos de sesiones de prueba previas
   de otras features (RF-13, RF-24, dedup, buffer, XAI), no tráfico de demo real. Es exactamente
   el comportamiento esperado de una tabla de captura incondicional (`write_evento_crudo()` se
   llama en TODOS los eventos, sin importar si son de prueba) — no es un bug ni algo a limpiar
   como parte de esta implementación.
3. Sin sorpresas en el mecanismo en sí: `UPDATE` de filas existentes (backfill) no disparó el
   trigger `BEFORE INSERT` — confirmado por el resultado (verify dio OK inmediatamente después del
   backfill, sin necesidad de deshabilitar el trigger), consistente con el hecho básico de
   Postgres de que los triggers `BEFORE INSERT` nunca corren en un `UPDATE`.

## Riesgo operativo documentado, no ejercitado en esta sesión

Ventana teórica entre "trigger instalado" y "backfill corrido": si un evento real llega a
`POST /eventos` en ese intervalo, el trigger vería la última fila del uid con `row_hash` aún
`NULL` y la trataría como "sin fila previa", rompiendo la cadena para ese uid. En esta sesión el
backfill corrió inmediatamente después de la migración, sin tráfico real de por medio — la
ventana no se ejercitó. El backfill es recompute completo determinístico por uid en cada corrida,
así que volver a correrlo sanaría cualquier fila afectada por esta ventana si llegara a ocurrir en
un despliegue futuro fuera de esta sesión controlada.

---

## Qué no se tocó

Scoring, features, notebooks, validador de esquema (RF-validacion-esquema), ninguna otra tabla.
`history_store.py` sin cambios. Sin commit, sin push.

## Archivos nuevos de esta sesión

- `api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql`
- `scripts/smoketest_jsonb_determinism.py`
- `scripts/backfill_hash_chain.py`
- `scripts/verify_hash_chain.py`
- Este documento.
