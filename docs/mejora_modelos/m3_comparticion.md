# M3. Variable de compartición externa (criterio escrito antes de medir, 16/11)

**Hipótesis (T4d):** compartir hacia afuera es el punto flojo. De los 5 casos `merece_revision` sin alerta, 2 son `comparticion_externa`, y en la muestra sin alerta 2 de 12 casos de esa categoría merecían revisión.

## Candidato (uno solo)
El IF vigente (sin país: `n_distinct_countries` constante en train) **más una 9.ª columna `n_share_events`**: conteo diario UTC de los 8 tipos de `SHARE_TYPES_V2` (`scripts/_score_common.py`), escalado con `StandardScaler` igual que el resto en Fase3.
- Lo demás queda igual: corte 2021-08-02, 200 árboles, contamination 0,02, random_state 42, mismas filas de train.
- Calibración: los nudos 0,80/0,95/0,99 se recalculan del candidato (`export_iso_calibracion.py`, mismo procedimiento).
- No se usa el feature set `v2` completo: cambia además los tipos de archivo, la zona horaria y la entropía, y eso es M4 (zona) o una pregunta aparte.

## Procedimiento
1. **Factibilidad fuera de línea** (sandbox `data/sandbox/20261116/mejora/m3/`):
   - se calculan los features desde los eventos y se reproduce una columna escalada vigente (`n_events`) como control de que la agregación y el escalado son los mismos;
   - se entrena el candidato, se puntúan los días DEV post-corte (ISO, calibración, decaimiento, `regla_piso`; la regla de ubicación da 0 en CLUE DEV) y se calculan las métricas del gate;
   - **control:** el mismo recorrido con el IF vigente tiene que reproducir el 1,81 % / 5,19 % vigente (±0,001). Si no lo reproduce, se frena.
2. Solo si pasa el punto 1: integración en la API (feature set nuevo, opt-in en config), `puntuar.py` con la raíz del candidato, regresión, paridad, suites y demo.

## Criterio (todas deben cumplirse)
1. **Gate RF-21:** FPR ≥ alto DEV ≤ vigente + 0,01 y p90 semanal ≤ vigente + 0,01.
2. **Conserva las 14** alertas `merece_revision` (nivel ≥ alto el mismo usuario-día).
3. **Etiquetado a ciegas de verdad** de las alertas nuevas: lote mezclado con señuelos (días sin alerta del mismo estrato, 1 por cada alerta nueva), generado por un script que **no imprime fechas, tipos ni el origen** de cada caso.
4. **Se promueve solo si la precisión provisional no baja** (merece / alertas, con IC por bootstrap de usuarios), respecto del 12,61 % vigente (14 de 111).
5. Si el punto 1 no da 0 diferencias en la regresión por un motivo estructural, queda como resultado negativo.

Las etiquetas de DEV dan una elección optimista y se declara así.

## Resultado (16/11)

### Paso 1: factibilidad fuera de línea
`data/sandbox/20261116/mejora/m3/factibilidad.py` → `resultado_factibilidad.json`.

**Controles:**
- la agregación reproduce `n_events` en el 99,985 % de las 61.284 filas del parquet de Fase3;
- la media cruda coincide con `scaler.mean_`.

| | FPR ≥ alto DEV | p90 semanal | alertas | crítico | anómalos IF en test |
|---|---|---|---|---|---|
| control (IF vigente, mismo recorrido) | 1,805 % | 5,185 % | 111 | 0,10 % | 0,83 % |
| referencia vigente (`scores_t4c_final_dev`) | 1,810 % | 5,185 % | 111 | — | 0,83 % |
| **candidato + `n_share_events`** | **2,310 %** | **5,479 %** | 142 | 0,08 % | 1,37 % |
| límite del gate (vigente + 0,01) | 2,810 % | 6,185 % | | | |

- **Criterio 1 (gate): pasa.**
- **Criterio 2: pasa.** Conserva las 14 y además alerta C138 (`comparticion_externa`), uno de los 3 casos que merecían revisión sin alerta. Cambian 57 usuario-días: 44 alertas nuevas y 13 que se pierden, todas `no_merece`.
- Salvedad: la réplica con 8 columnas no reproduce bit a bit al IF vigente, porque el orden de las filas de train difiere del de `iso_sin_pais.py`. La comparación candidato contra vigente incluye ese ruido de entrenamiento.

### Paso 1b: etiquetado a ciegas (criterio 3)
- `armar_lote.py` arma el lote: 36 alertas nuevas sin etiqueta previa (las otras 8 ya tenían) y 36 señuelos (días sin alerta en ambos modelos, mismos usuarios).
- El orden se mezcla con semilla 0. La clave va a `clave_m3.csv` (SHA-256 en `clave_m3.sha256`) y el script no imprime nada del caso.
- Las fichas salen de `scripts/etiquetado/fichas.py`, sin scores. Se etiquetó con `protocolo_etiquetado.md` sin abrir la clave. Etiquetas en `lote/etiquetas_m3.csv` (SHA-256 en `etiquetas_m3.sha256`).

| tipo (de la clave, abierta al final) | merece_revision | no_merece |
|---|---|---|
| alerta nueva | 6 | 30 |
| señuelo | 0 | 36 |

Los 6 son `comparticion_externa`: links públicos o edición pública sobre carpetas con contenido previo, o sacar la clave por primera vez.

**Criterio 4 (precisión provisional, con todas las alertas etiquetadas):**

| | alertas | merece | precisión | IC 95 % (bootstrap por usuario) |
|---|---|---|---|---|
| vigente | 111 | 14 | 12,61 % | 7,1–29,6 % |
| **candidato** | 142 | 21 | **14,79 %** | 9,4–25,8 % |

**Pasa:** no baja.

Salvedades declaradas:
- el etiquetador conocía la hipótesis (compartición) aunque no el origen de cada caso;
- las etiquetas son provisionales, de un solo etiquetador, igual que las 403 anteriores;
- la elección se hace con DEV y es optimista;
- 0 de 36 señuelos merecían revisión: el lote no infló los `merece`.

### Paso 2 (16/11): integración y demo; se frena la promoción
- **API:** feature set `v1c` opt-in (`features.py`; con `feature_set` ausente sigue v1). `puntuar.py` con la raíz del candidato da 2,316 % / 5,479 %: **el gate promueve**.
- **Paridad:** los 6.132 días DEV post-corte coinciden exactos con el parquet fuera de línea. El `max|diff|` de 4,0e-03 sobre días previos al corte es el mismo orden que el vigente (3,4e-03 y 7,3e-03 en corridas anteriores): diferencia conocida entre Fase3 y los eventos deduplicados.
- Suites: API 563, agente 203. `ensayo_demo_pep.py` con VPN: crítico en el evento #41 con acción confirmada.
- **Hallazgo, `demo_exfil.py` con agente real en dry-run contra la API local, sin VPN:**
  - vigente (control, misma máquina y mismo guion): máximo `alto` (74,2);
  - **candidato: `critico` (90,6) por el ISO, sin regla de ubicación.**
  - La causa está en el contrato del evento: el agente manda cada conexión de red saliente como `public_share_accessed` (`agent/collectors.py`, `NETWORK_CONNECTION`), uno de los 8 tipos de `SHARE_TYPES_V2`. En el host, la variable nueva cuenta conexiones de red, no compartición: cambia su significado, igual que la zona horaria en M4.
- Se restauraron los artefactos vigentes (hash = inicial) y se cortó la regresión, que ya no aplica.

## Enmienda 1 (16/11, después de ver la demo): `n_share_events` sin `public_share_accessed`
- **Qué se vio:** lo de arriba. Además, en CLUE `public_share_accessed` es el 1,7 % de los eventos de compartición (102 de 6.086).
- **Candidato enmendado (decisión del autor):** el mismo `v1c`, pero `n_share_events` cuenta los **7** tipos de compartición sin `public_share_accessed`. En el agente, el contrato no produce ninguno de esos 7, así que en el host la columna vale 0, que es lo que el modelo vio en la mayoría de los días de train. No cambia el contrato.
- **Criterio (mismo de arriba, más uno):**
  1. gate RF-21;
  2. las 14 más C138;
  3. etiquetado a ciegas de las alertas nuevas que no tengan etiqueta (mismo procedimiento, con señuelos);
  4. precisión provisional ≥ 12,61 %;
  5. **nuevo:** `demo_exfil.py` sin VPN, con el agente, no pasa de `alto` (como el vigente) y con VPN llega a `critico` con la regla.
- Sigue siendo una elección con DEV, optimista; y ya es la segunda versión del candidato (se declara).

### Resultado de la enmienda 1 (16/11)
`m3/v7/factibilidad.py` y `puntuar.py --artifacts-dir data/sandbox/20261116/mejora/m3/v7/cand --tag m3_v7`:
- **Gate: promueve.** FPR ≥ alto DEV 2,316 % y p90 semanal 4,854 %, contra el vigente 1,810 % y 5,185 %.
- Conserva las 14 más C138. Hubo una sola alerta sin etiqueta; con un lote ciego de 2 casos (`v7/clave_v7.csv`, `v7/lote/etiquetas_v7.csv`) quedó `merece`, y el señuelo `no_merece`.
- **Precisión provisional: 15,49 %** (22 de 142, IC 9,7–27,3 %), contra 12,61 %. Pasa.
- **Pendiente** para promover: criterio 5 (`demo_exfil.py` con agente, sin VPN ≤ alto y con VPN crítico), regresión `iso`, suites y cierre M8. Hasta ahora el default **no cambió** (hash = inicial).

### Criterio 5 de la enmienda 1 (16/11, segunda sesión): **no pasa → resultado negativo**
Montaje: API en 127.0.0.1:8011 (`SCORING_FAKE_REDIS=1`, `SUPABASE_DB_URL` vacía, `SCORING_TERCER_MODELO=iso`, admin key de prueba), agente real `--allow-admin-key --dry-run-enforcement --country AR` y `demo_exfil.py --ciclos 14 --pausa 1.2 --no-notify` (guion largo de la demo, sin VPN). Mismo guion y máquina para el candidato y el control. Niveles leídos del log del agente (`data/sandbox/20261116/mejora/m3/v7/demo/*.log`).

| modelo | eventos puntuados | nivel máximo sin VPN | score máximo |
|---|---|---|---|
| vigente (control) | 113 | `alto` | 89,50 |
| **candidato v7** | 129 | **`critico`** (1 evento, `file_written`, acción `terminar_y_denegar`) | **90,48** |

- **Criterio 5: no pasa.** Sin VPN el candidato cruza el umbral 90 por el ISO, sin regla de ubicación. No se corre la variante con VPN: el criterio ya falló.
- Se restauraron los 5 artefactos desde `respaldo_vigente/`; hash = `hash_inicial.txt` (15/15 OK). **El default no cambia.**
- No se repite la corrida buscando un resultado distinto: el criterio se fijó antes y se aplica a la primera medición.
- **Hallazgo lateral:** con el guion largo, el vigente también queda a 0,5 puntos del crítico sin VPN (89,50). El margen de la demo es chico con cualquier modelo; va al plan siguiente como "techo `alto` en frío para el crítico".
- `hash_promocion_m3.txt` corresponde al candidato v1 (8 tipos), no al v7; queda como registro histórico.
