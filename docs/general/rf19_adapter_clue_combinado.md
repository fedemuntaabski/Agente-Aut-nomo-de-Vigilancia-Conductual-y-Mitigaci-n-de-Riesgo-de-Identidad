# RF-19 — adapter clue_combinado.json (captura → pipeline offline)

Rama: `feature/rf19-adapter-clue-combinado` (creada desde
`feature/rf19-eventos-crudos`). Nada commiteado.

## Alcance de esta sesión

Solo construir y correr el script adapter que combina `data/clue.json`
(CLUE-LDS, real) con la captura real de `eventos_crudos` en un único archivo
JSON-lines, `data/clue_combinado.json`, con la misma forma que consume
`Fase1_analisis.ipynb`. Motivo: `docs/general/diagnostico_adapter_rf19_pipeline.md`
concluyó que Fase1-6 no soporta inyección incremental sin tocar los
notebooks, y que la única vía sin editarlos es reprocesar el pipeline
completo sobre un archivo combinado.

No se corrió ningún notebook. No se tocó `eventos_crudos` (solo lectura). No
se agregó lógica de umbral de volumen (tarea de scheduler, fuera de
alcance).

## Script

`scripts/export_clue_combinado.py`. Lee `payload` de todas las filas de
`eventos_crudos` (ordenadas por `id`), copia `data/clue.json` byte a byte
(sin reparsear — evita el costo y el riesgo de drift de formato de
reserializar 50M+ líneas), agrega cada `payload` como línea JSON propia al
final, y se autovalida (conteo de líneas exacto + parseo de la muestra
nueva con `json.loads`).

Decisión explícita documentada en el código: **concatenación simple, sin
deduplicar ni filtrar** — `eventos_crudos` es captura real append-only,
`clue.json` es el dataset CLUE-LDS original (real, seudonimizado), no se espera overlap entre
ambos.

## Comando corrido y output real

```
.venv/Scripts/python.exe scripts/export_clue_combinado.py
```

```
eventos_crudos: 1 filas leídas.
Contando líneas de data/clue.json (puede tardar ~20-30s)...
data/clue.json: 50522931 líneas.
Construyendo .../data/clue_combinado.json...
Validadas 1 líneas de muestra del bloque nuevo (1 líneas totales agregadas).
=== RESUMEN ===
clue.json:            50522931 líneas
eventos_crudos:       1 filas
clue_combinado.json:  50522932 líneas -> .../data/clue_combinado.json
Decisión: concatenación simple, sin dedup ni filtro (eventos_crudos es captura real append-only, sin overlap esperado con CLUE-LDS; corrección 2026-10-17: sí hubo overlap, 27 replays de regresión, filtrados desde el 06/10 por `motivo_exclusion`).
Pendiente manual: en scripts/Fase1_analisis.ipynb, cambiar
  DATA_PATH = Path('../data/clue.json')
por
  DATA_PATH = Path('../data/clue_combinado.json')
y correr Fase1-6 completo (minutos-horas de cómputo) — no se ejecuta en esta sesión, queda a criterio del autor.
```

Aserción interna del script: `50522932 == 50522931 + 1` — pasó.

(Nota: la consola de Windows del venv muestra los acentos con mojibake por
codificación del terminal — no afecta el contenido real del archivo
generado ni el resultado de las validaciones, que son sobre bytes/JSON, no
sobre texto impreso.)

`Python-dotenv could not parse statement...`: warnings preexistentes por el
formato de `.env` (líneas de comentario sin `#`), no relacionadas con este
script — no se tocó `.env`.

## Muestra validada

Única fila real en `eventos_crudos` hoy (el smoke test de
`docs/general/rf19_validacion_e2e.md`), tal como quedó escrita al final de
`data/clue_combinado.json`:

```json
{"id": 900001, "uid": "smoketest-rf19-1787420653", "role": null, "time": "2026-08-22T14:50:00Z", "type": "file_created", "params": {"path": "C:/demo/rf19_smoketest.txt", "process": "notepad.exe"}, "uidType": "user", "location": null, "isLocalIP": null}
```

Campos verificados por el script (presencia + tipo): `id:int, time:str,
uid:str, uidType:str, type:str, params:dict`, y presencia (aunque sea
`None`) de `location, role, isLocalIP`. Todos correctos.

Diferencia de formato ya conocida y aceptada (documentada en el diagnóstico
previo): en `clue.json` original, los campos opcionales se omiten del todo
cuando no aplican; en las filas venidas de `eventos_crudos` aparecen
siempre como key, con valor `null`. `Fase2_limpieza.ipynb` ya tolera ambos
casos.

## Paso manual pendiente (NO ejecutado en esta sesión)

En `scripts/Fase1_analisis.ipynb`, cambiar la constante:

```python
DATA_PATH = Path('../data/clue.json')  # ajustar según tu estructura de carpetas
```

por:

```python
DATA_PATH = Path('../data/clue_combinado.json')  # ajustar según tu estructura de carpetas
```

Es el único cambio necesario — una constante, sin tocar lógica del
notebook. Correr Fase1-6 completo sobre el archivo combinado es del orden
de minutos-horas de cómputo (pase completo sobre ~50.5M líneas sin
checkpointing) y queda a criterio del autor disparar cuándo reentrenar de
verdad.

## Qué no se hizo

- No se corrió ni modificó ningún notebook.
- No se escribió ni borró nada en `eventos_crudos` (solo `SELECT`).
- No se agregó lógica de umbral de volumen mínimo.
- No se commiteó ni pusheó nada.
