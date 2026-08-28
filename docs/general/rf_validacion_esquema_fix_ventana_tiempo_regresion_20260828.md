# Fix: `SCORING_DISABLE_TIME_WINDOW` para desbloquear run_regression_test.py

2026-08-28, misma rama `feature/rf-validacion-esquema`. Sigue a `docs/general/rf_validacion_esquema_implementacion_20260828.md`, que había dejado documentado que la ventana de 90 días/5 min de `time` (RF-validacion-esquema) rompe `scripts/run_regression_test.py` porque el dataset real (`data/clue.json`, fixtures de `reports/score_hibrido/regresion_fase7/`) tiene timestamps de 2017.

Decisión del autor: la ventana sigue siendo regla de negocio real, activa siempre en producción; el regression test necesita un flag de entorno para desactivarla solo en su propio contexto, sin tocar fixtures ni reescribir timestamps. Sin commit — pendiente del autor.

## 1. Qué se implementó

### `api/app/scoring/schemas.py`

- `import os` agregado (no estaba).
- `_validate_time_iso8601`: el bloque de chequeo de ventana (futuro >5min / pasado >90 días) quedó envuelto en `if os.getenv("SCORING_DISABLE_TIME_WINDOW") != "1":`. El parseo ISO8601 previo (y su 422 si no parsea) sigue corriendo siempre, sin excepción — el flag no lo toca.
- Mismo patrón de nombre/convención que `SCORING_FAKE_REDIS` (`os.getenv("SCORING_FAKE_REDIS") == "1"`, `redis_state.py:105`).
- `id: int = Field(ge=0)` y el middleware de 256KB en `main.py` no se tocaron — fuera de alcance de este fix.

### `scripts/run_regression_test.py`

- Junto a `os.environ.setdefault("SCORING_FAKE_REDIS", "1")` (línea 67), se agregó `os.environ.setdefault("SCORING_DISABLE_TIME_WINDOW", "1")`. Mismo mecanismo: seteado dentro del propio script, no en el entorno externo de quien lo corre.

## 2. Verificación — sin flag (default/producción)

`TestClient(app)`, `SCORING_FAKE_REDIS=1`, sin setear `SCORING_DISABLE_TIME_WINDOW`, con la key de administrador real del `.env` raíz (`X-API-Key`) — nota de entorno: en PowerShell/Windows, `$env:VAR=""` borra la variable en vez de dejarla vacía (a diferencia de bash), así que la ruta "keys vacías" del docstring del script no aplica igual en este shell; se usó la key real vía header en vez de pelear con esa diferencia de plataforma.

| caso | resultado |
|---|---|
| `time` año `0001` | **422** — `"time no puede tener mas de 90 dias de antiguedad"` |
| `time` año `9999` | **422** — `"time no puede estar mas de 5 minutos en el futuro"` |

Re-confirmado una segunda vez después de probar el flag activo (para descartar que quedara pisado): mismos dos 422, mismos mensajes. **Sin regresión en el comportamiento default.**

## 3. Verificación — con flag activo

Mismo `TestClient`, `SCORING_DISABLE_TIME_WINDOW=1`, reproduciendo los primeros 3 eventos reales de `reports/score_hibrido/regresion_fase7/big-maroon-lynx-radiocontroller.jsonl` (mismo uid/fixture que en la sesión anterior daba 422 en los tres):

| timestamp | resultado (sesión anterior, sin flag) | resultado (esta sesión, con flag) |
|---|---|---|
| `2017-07-07T10:00:02Z` | 422 | **200 OK** |
| `2017-07-07T10:00:03Z` | 422 | **200 OK** |
| `2017-07-07T10:00:03Z` | 422 | **200 OK** |

El flag deja pasar los timestamps de 2017 sin tocar el resto de la validación de `time` (formato ISO8601 sigue exigido, no probado a fallar acá porque los timestamps del fixture son válidos).

## 4. Corrida completa de `scripts/run_regression_test.py`

Ejecutado desde `api/` (mismo cwd que usa el resto de la infraestructura del repo), con el flag ya seteado internamente por el script. Resultado: **mismo `FileNotFoundError` preexistente** ya documentado en la sesión anterior, sin relación con este fix:

```
FileNotFoundError: ...\reports\score_hibrido\ejemplos_decaimiento.csv
```

Con una precisión nueva sobre dónde ocurre: `pd.read_csv(DECAIMIENTO_CSV)` es la **primera línea de `main()`** (`run_regression_test.py:224`), antes de abrir `TestClient(app)` y antes de cualquier `POST /eventos`. Es decir, el script corta por este gap de archivo faltante **antes** de llegar al replay — no hay forma de que la corrida completa del script en sí confirme "avanzó más allá del primer evento sin 422s de fecha", porque nunca llega a mandar un evento.

Ese punto queda cubierto igual, pero por la verificación de la sección 3: usa el mismo mecanismo (`TestClient` + `SCORING_FAKE_REDIS=1` + flag) sobre el mismo fixture (`big-maroon-lynx-radiocontroller`, el uid de `FULL_HISTORY_CONVERGENCE_UID` que usa el script) y confirma 200 OK en vez de los 422 que darían sin el flag. La causa raíz de por qué el replay real del script no llega a ejercitarse es el archivo `ejemplos_decaimiento.csv` faltante en este entorno — gap de datos/entorno preexistente, no generado ni tocado por este cambio ni por el de la sesión anterior. Sigue sin resolverse (no era parte del pedido); si se resuelve en otra sesión, la corrida completa del script debería confirmar el mismo resultado que la sección 3 ya adelanta.

## 5. Resumen

| verificación | resultado |
|---|---|
| Sin flag, `time` 0001/9999 | 422 igual que antes — sin regresión |
| Con flag, timestamps 2017 del fixture real | 200 OK — desbloqueado |
| Corrida completa `run_regression_test.py` | Corta antes del replay por `ejemplos_decaimiento.csv` faltante (gap preexistente, no relacionado); el punto de la ventana de 90 días queda confirmado indirectamente vía la sección 3 |
