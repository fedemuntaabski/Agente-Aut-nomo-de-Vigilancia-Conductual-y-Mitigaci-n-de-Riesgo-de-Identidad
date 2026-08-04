# Ensayo rate-limit — 2026-08-03

Continuación de [ensayo_e2e_20260803.md](ensayo_e2e_20260803.md). Ese ensayo encontró
no-determinismo severo entre dos corridas idénticas de `demo_exfil.py` (una se plantó
en `alto` 14 ciclos, la otra saltó a `critico` en el mismo segundo). Hipótesis a
validar: el tope de 40 eventos/minuto del `Debouncer` (`agent/collectors.py`) descarta
eventos de forma dependiente del timing exacto de cada corrida, por lo que el modelo
ve conjuntos de datos distintos entre corridas "iguales" — no sería el modelo
inestable, sino el recorte de entrada el que varía.

**Regla fija de esta sesión**: todas las corridas de `agent.main` llevan
`--dry-run-enforcement`. Ninguna corrida real. No se vuelve a ejercitar enforcement
real hoy.

## Resumen ejecutivo

**Hipótesis CONFIRMADA.** El tope de 40 eventos/minuto del `Debouncer` era, en
efecto, la causa del no-determinismo observado en el ensayo anterior. Con el tope
subido a 300 (`--max-events-per-minute 300`), tres corridas idénticas de
`demo_exfil.py` dieron trayectorias de score consistentes entre sí: las 3 llegaron
a `nivel=alto` (nunca `critico`), con scores en el evento de activación de VPN
dentro de una banda de 3 puntos (69.4–71.6) y techos finales dentro de 2 puntos
(86.1–88.2) entre sí. Cero eventos descartados por tope en las 3 corridas. Contra
esto, el ensayo anterior (tope en 40) había mostrado una diferencia de ~28 puntos
de score en el mismo punto de dos corridas "idénticas", con una llegando a
`critico` y la otra plantándose en `alto`.

**Recomendación**: el default de `max_events_per_minute` (40) hace que el resultado
de una demo en vivo no sea predecible corrida a corrida — vale la pena, de cara a
la presentación real del PFI, subir el default en `agent/config.py` o al menos
documentar y recordar pasar `--max-events-per-minute` alto explícitamente para esa
demo. No se aplicó ningún cambio de código en este ensayo, sólo se corrió con el
flag. Ver Paso 3 para el detalle completo de la recomendación y sus alternativas.

**Hallazgo colateral no perseguido hoy**: en una de las corridas (contaminada por
un descuido metodológico propio, ver Paso 1), con RU activo desde el login en vez
de a mitad de sesión, el score nunca cruzó a `alto` — sugiere que el modelo puede
estar reaccionando más a la *transición* de país que al hecho estático de estar en
un país distinto. Anotado como hipótesis para una sesión de lectura de código
aparte, no investigado más en este ensayo.

## Paso 0 — housekeeping

- `C:/PFI_DEMO/confidencial`: **no** estaba vacía. Quedó `dump_07.dat` (4200 bytes),
  residuo del ciclo 7 de la corrida real del ensayo anterior — el proceso fue
  terminado por el enforcement real antes de llegar al `unlink()` de ese ciclo. No se
  repobló ni se borró: `demo_exfil.py` sobreescribe (`write_text`) ese mismo nombre de
  archivo en su propio ciclo 07, así que no debería causar fallas ni afectar el
  escenario. Documentado como posible fuente menor de variación (el filesystem ve un
  `write` en vez de `create` en el ciclo 07 de la primera de las 3 corridas de hoy),
  no se considera relevante para la hipótesis bajo prueba.
- Puerto 8001: libre.
- Procesos de la sesión anterior (uvicorn/agent.main/demo_exfil.py): ninguno
  corriendo.
- `C:/PFI_DEMO/country_override.txt`: no existía (ya lo había limpiado el `--revert`
  del ensayo anterior). Nada que borrar.

Conclusión: entorno limpio para arrancar, con la única salvedad de `dump_07.dat`
documentada arriba.

## Paso 1 — tres corridas idénticas

Cada corrida: API nueva (`SCORING_FAKE_REDIS=1`, `SCORING_API_KEY=ASD`,
`SCORING_ADMIN_KEY=ASD`, puerto 8001) → agente
(`--dry-run-enforcement --max-events-per-minute 300`) → `demo_exfil.py --ciclos 14
--pausa 1.2 --vpn RU --vpn-desde-ciclo 7`, mismos parámetros que el ensayo anterior.

### Corrida 1

- API: `docs/logs/ratelimit_api_1.log`, startup OK.
- Agente: `docs/logs/ratelimit_agent_1.log`, `dry_run=True`, arrancó `12:12:11`.
- `demo_exfil.py`: `docs/logs/ratelimit_demo_exfil_1.log`, exit 0.
- **`Tope de ... eventos/minuto alcanzado`**: 0 ocurrencias — con el tope en 300 no
  se descartó ni un evento en toda la corrida. Confirma que con 14 ciclos a
  `--pausa 1.2` el volumen real generado ronda por debajo de 300/min (contra
  saturación repetida a 40/min).
- **Nivel máximo**: `alto`. Nunca `critico`.
- **Primer `nivel=alto`**: `12:13:03,233` (`file_written`, score=70.37,
  cobertura=parcial) — ocurre ANTES de que el país simulado entre en efecto.
  Fluctuó de vuelta a `medio` un rato después (score bajó a ~52-53 entre
  `12:13:09`–`12:13:14`), y volvió a `alto` de forma estable después de la
  activación de RU.
- **País simulado (RU) entra en efecto**: `12:13:16,868`.
- **Score en el evento RU**: `69.39` (`file_written`, mismo timestamp `12:13:16,880`).
- **Score 5 eventos después**: `69.37` (`12:13:19,889`) — prácticamente sin cambio.
- Score final de la corrida (~`12:14:18`): `88.24` — techo alcanzado sin cruzar a
  crítico.

### ⚠️ Hallazgo — `country_override.txt` sobrevive entre corridas, contamina la corrida 2

`demo_exfil.py` escribe `C:/PFI_DEMO/country_override.txt` en su ciclo 7 (`--vpn-desde-ciclo 7`)
y nada lo borra automáticamente entre corridas dry-run (a diferencia de `--revert`,
que sólo se usa — y sólo tiene sentido usar — después de enforcement real). El Paso
0 de este ensayo sólo contempló limpiarlo una vez al principio de la sesión, no
entre cada una de las 3 corridas. Resultado: la corrida 2 arrancó con
`country_override.txt=RU` ya presente desde la corrida 1, y el log lo confirma:

```
1: 12:15:40,310 - INFO - Agente PEP activo. ...
2: 12:15:40,312 - WARNING - Pais SIMULADO: los eventos se declaran desde RU ...
```

La advertencia de país simulado aparece en la línea 2, **antes de que `demo_exfil.py`
llegara a correr siquiera un ciclo**. La corrida 2, tal como se ejecutó, tuvo RU
activo desde el evento 1, no desde el ciclo 7 como las otras — **no es comparable a
las demás para la métrica "score en el evento RU / 5 eventos después"**. Se descarta
para esa comparación puntual, pero se conserva el log
(`docs/logs/ratelimit_agent_2.log` / `ratelimit_demo_exfil_2.log`) como evidencia,
sin borrar nada.

Se corrigió borrando el archivo antes de continuar, y se repite la corrida como
"corrida 2 (redo)" con logs `_3` (por orden de ejecución real). La corrida que
iba a ser la "corrida 3" del plan pasa a `_4`. Se documenta la renumeración acá
para que quede trazable — el contenido sigue siendo 3 corridas válidas y
comparables entre sí para la hipótesis del rate limit, más una corrida descartada
por este motivo aparte.

**Dato curioso de la corrida 2 contaminada, a título informativo** (no se investiga
más hoy, sólo se registra): con RU activo desde el evento 1, la corrida **nunca
llegó a `nivel=alto`** — se quedó en `medio` toda la corrida (score final ~57.97,
vs. ~88 en la corrida 1 limpia), y tampoco disparó ningún `Tope de`. Sugiere que el
salto de nivel puede depender más de la *transición* AR→RU a mitad de sesión que de
"estar en RU" como hecho estático — si el país ya es RU desde el login, quizás no
hay señal de cambio que el modelo interprete como anómala de la misma forma. Es
una hipótesis nueva, no confirmada, para una sesión aparte de lectura de código
(`hybrid_service.py` / feature de país), no se persigue más en este ensayo.

### Corrida 2 (redo, logs `_3`)

`country_override.txt` confirmado ausente antes de arrancar (verificado en las 2
primeras líneas del log: `Agente PEP activo` seguido de `login_successful`, sin
`Pais SIMULADO` prematuro). `demo_exfil.py` exit 0.

- **`Tope de ... eventos/minuto alcanzado`**: 0 ocurrencias.
- **Nivel máximo**: `alto`. Nunca `critico`.
- **País simulado (RU) entra en efecto**: `12:20:43,626`.
- **Score en el evento RU**: `71.57` (`file_created`, mismo timestamp `12:20:43,638`,
  `nivel=alto` desde ese mismo evento — a diferencia de la corrida 1, acá el salto a
  `alto` coincide exactamente con la activación de RU, no antes).
- **Score 5 eventos después**: `71.57` (`12:20:47,523`) — estable, igual que en la
  corrida 1.
- Score final de la corrida (~`12:21:47`): `86.09` — consistente con el techo ~88
  de la corrida 1, nunca cruza a crítico.

### Corrida 3 (logs `_4`)

`country_override.txt` confirmado ausente antes de arrancar. `demo_exfil.py`
exit 0.

- **`Tope de ... eventos/minuto alcanzado`**: 0 ocurrencias.
- **Nivel máximo**: `alto`. Nunca `critico`.
- **País simulado (RU) entra en efecto**: `12:23:46,691`.
- **Score en el evento RU**: `70.32` (`file_created`, mismo timestamp
  `12:23:46,702`, `nivel=alto` desde ese mismo evento).
- **Score 5 eventos después**: `70.32` (`12:23:49,055`) — estable.
- Score final de la corrida (~`12:28:26`): `86.46`.

## Paso 2 — comparación

Las 3 corridas válidas (1, 2-redo/`_3`, 3/`_4`), todas con `--max-events-per-minute
300`, mismos parámetros de `demo_exfil.py`:

| Métrica | Corrida 1 | Corrida 2 (redo) | Corrida 3 |
|---|---|---|---|
| `Tope de ... alcanzado` | 0 | 0 | 0 |
| Nivel máximo | alto | alto | alto |
| ¿Llegó a crítico? | No | No | No |
| Score en evento RU | 69.39 | 71.57 | 70.32 |
| Score 5 eventos después de RU | 69.37 | 71.57 | 70.32 |
| Δ score (RU → +5 eventos) | -0.02 | 0.00 | 0.00 |
| Score final de la corrida | 88.24 | 86.09 | 86.46 |
| Hora de activación RU | 12:13:16 | 12:20:43 | 12:23:46 |

Comparado contra el ensayo anterior (tope default 40/min, sin este control): ahí
una corrida se había estabilizado en `alto` durante 14 ciclos completos y la otra
había saltado a `critico` (score ~97.7) en el mismo segundo en que RU entraba en
efecto — una diferencia de ~28 puntos de score en el mismo evento equivalente entre
corridas "idénticas". Acá, con el tope en 300, las 3 corridas caen dentro de una
banda de **3 puntos de score** (69.4–71.6) en el evento RU, y las 3 se estabilizan
en un techo de **86–88**, ninguna cruza a `critico`. Cero eventos descartados por
tope en las 3.

## Paso 3 — conclusión

## Paso 3 — conclusión

**Hipótesis CONFIRMADA.** Con `--max-events-per-minute 300` (vs. el default de 40),
el tope nunca se activó en ninguna de las 3 corridas, y las 3 dieron trayectorias
de score consistentes entre sí — mismo nivel máximo (`alto`, nunca `critico`),
scores en el evento de activación de RU dentro de una banda de 3 puntos, y techos
finales dentro de 2 puntos entre sí. Esto contrasta fuertemente con el ensayo
anterior (tope en 40), donde dos corridas "idénticas" dieron una diferencia de ~28
puntos de score en el mismo punto de la secuencia, una nunca cruzando `alto→critico`
y la otra saltando directo a `critico`.

La lectura más simple: con el tope en 40/min, `demo_exfil.py` genera más eventos por
minuto de los que el debouncer deja pasar (confirmado en el ensayo anterior: decenas
de descartes por corrida), y **qué eventos específicos se descartan depende del
timing exacto de esa corrida** — jitter de scheduling del proceso, orden de llegada
al agente, etc. Como el score híbrido no es una simple suma (hay agregados,
`cobertura` que depende de qué tipos de evento se vieron, y probablemente términos
no lineales), perder un subconjunto distinto de eventos en cada corrida produce
agregados distintos y, en el peor caso, cruces de umbral distintos — no porque el
modelo sea inestable, sino porque cada corrida "idéntica" en realidad terminaba
viendo un dataset distinto de entrada. Con el tope alto, el agente no descarta nada
y el modelo ve siempre el mismo conjunto completo de eventos generado por
`demo_exfil.py`, y responde de forma consistente.

**Recomendación (no aplicada, para que decida el autor)**: `max_events_per_minute`
es un parámetro operativo del agente (`agent/config.py`), no uno de los parámetros
de negocio "fijos" del score híbrido (`w_iso`, `vida_media_dias`, umbrales,
`regla_piso`) — no debería requerir el mismo nivel de evidencia para tocarlo. Dicho
esto, dos caminos razonables:
- Subir el default de `DEFAULT_MAX_EVENTS_PER_MINUTE` en `agent/config.py` para que
  la demo real no dependa de acordarse de pasar el flag — el riesgo de un tope bajo
  no es solo cosmético, como muestra este ensayo: cambia qué nivel de riesgo termina
  reportando la API para el mismo comportamiento real.
- O dejarlo en 40 por diseño (si hay una razón de negalo — ej. simular una
  limitación real de throughput de un colector) y documentar explícitamente que la
  demo en vivo debe correr con `--max-events-per-minute` alto para que el resultado
  sea reproducible frente al evaluador, ya que a 40 el resultado de la demo en vivo
  no es predecible corrida a corrida.

De cualquier manera, el valor de 40 tal como está hoy hace que la demo en vivo sea
un juego de azar entre "se planta en alto" y "salta a crítico" — eso sí amerita una
decisión consciente antes de la presentación real del PFI, no dejarlo como está por
default sin más.

## Cierre

Todos los procesos (API, agente, `demo_exfil.py`) detenidos entre y después de cada
corrida. Verificación final: puerto 8001 sin listener (sólo conexiones en
`TimeWait`, residuales y normales tras cerrar el proceso), sin procesos
`uvicorn`/`agent.main`/`demo_exfil.py` corriendo. `country_override.txt` borrado al
final para no contaminar la próxima sesión. Ningún log de `docs/logs/` fue borrado.

Reglas de la sesión respetadas: todas las corridas de `agent.main` llevaron
`--dry-run-enforcement`, ninguna corrida real, no se ejercitó enforcement real en
ningún momento de este ensayo.
