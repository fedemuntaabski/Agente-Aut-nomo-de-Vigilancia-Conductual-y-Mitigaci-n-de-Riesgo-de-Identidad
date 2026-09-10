# Fix del ruido de navegador en modo `en_aprendizaje` — lista de coalescencia

**Fecha**: 2026-09-10
**Rama**: `analysis/preguntas-migracion-aws`
**Estado**: implementado en working tree, **sin commitear** — pendiente de revisión del autor.
**Alcance**: `agent/` (PEP) únicamente. Cero cambios en `api/`, en el contrato del evento, en los
modelos y en el frontend.

---

## 1. Problema

Confirmado con evidencia en `docs/general/resumen_sesion_3_tareas_20260909.md` (tarea 3): la denylist
de `ProcessCollector` agregada con CU-04 (`DEFAULT_PROCESS_NOISE_DENYLIST`, `agent/config.py`) filtra
correctamente el ruido de procesos de sistema Windows (`svchost.exe`-clase) pero **no cubre procesos
de navegador del mismo usuario/sesión** — `chrome.exe` en la medición original, `brave.exe` en la del
09-09. Ese ruido solo alcanzaba para agotar el `umbral_aprendizaje` (20 eventos por default) en
~2.3 minutos sin actividad real del usuario.

La causa mecánica: Chromium corre decenas de procesos hijo con el mismo nombre (renderer, GPU,
utility) y los recicla constantemente. `ProcessCollector` difunde el set de PIDs, así que cada
renderer que nace o muere es un `app_enabled`/`app_disabled` propio. El `dedup_key` era
`start:{pid}`/`end:{pid}` — por PID —, así que la ventana de 2s del `Debouncer` nunca los colapsaba.

Dos enfoques ya estaban evaluados y descartados en sesiones previas:

- **Filtrar por dueño de sesión** — rechazado en `docs/general/sesion_cu04_en_aprendizaje.md`: tapaba
  señal legítima.
- **Meter navegadores en la denylist** — mismo trade-off: mutea el navegador por completo.

---

## 2. Opciones evaluadas en esta sesión

### (a) Extender `DEFAULT_PROCESS_NOISE_DENYLIST` con navegadores — descartada

Es literalmente el trade-off ya rechazado. Además su modo de falla es el peor posible: si el nombre
del navegador está mal escrito o falta uno, la consecuencia es **señal perdida en silencio**. Se
pierde la capacidad de detectar uso de navegador como señal de comportamiento, que es exactamente lo
que el autor no quiso ceder.

### (b) Distinguir apertura/cierre de navegador de actividad real adentro — **imposible hoy**, descartada

Verificado en código, no asumido. El payload de un evento de proceso es únicamente
`{"process": "<basename.exe>"}` (`agent/collectors.py`, `EventFactory.build`): **no viajan pid,
cmdline, ruta ni título de ventana**. El propio comentario del lado API lo confirma
(`api/app/scoring/hybrid_service.py:177-181`: *"agent/collectors.py nunca manda cmdline ni ruta
completa, solo nombre de archivo/proceso"*).

O sea: el spawn de un renderer y el lanzamiento del navegador son **literalmente el mismo evento en
el cable**. No hay nada que discriminar. Implementarlo exigiría leer `cmdline()` por proceso en cada
ciclo (costo real en Windows, vía `ReadProcessMemory` — el mismo costo que `NetworkCollector` ya
paga solo sobre los PIDs matcheados) **y** ampliar el contrato del evento, que es una invariante
explícitamente marcada como frágil. Mecanismo nuevo grande para un problema de ruido: descartada.

### (c) Lista de coalescencia — **ELEGIDA**

Una **segunda lista de nombres, más blanda que la denylist**: no mutea, **colapsa**. Para un nombre
en esa lista, `ProcessCollector` emite `app_enabled` solo en la transición *no corría → corre*, y
`app_disabled` solo en *corre → dejó de correr*. Todo el churn intermedio no emite nada. Los nombres
fuera de la lista conservan exactamente el comportamiento per-PID de antes.

**Por qué esta y no las otras:**

- **No repite el trade-off rechazado.** "El usuario abrió el navegador" se sigue reportando; lo que
  desaparece es el churn de renderers, que no es una acción del usuario.
- **Falla hacia el statu quo, no hacia la pérdida.** Un navegador que falte en la lista genera ruido
  como hoy. Con la opción (a), faltar en la lista significaba señal muteada. La asimetría de los
  modos de falla es el argumento decisivo entre (a) y (c).
- **Reusa el mecanismo que ya existe** (una tupla de nombres en `config.py`), sin dependencias
  nuevas — filosofías #9 (extender antes que reescribir) y #11 (minimizar dependencias).
- **Cero cambio de contrato**: no agrega campos a `params`, no toca `EventoIn`, no requiere migración
  SQL ni reentrenamiento.

### Descartada también: subir `umbral_aprendizaje`

No es un fix, solo corre el problema de lugar — y toca un parámetro de negocio sin evidencia nueva,
contra la filosofía #4.

---

## 3. Por qué el churn de navegador no era señal (verificado contra el feature set)

Esta es la justificación central del cambio, contrastada contra `api/app/scoring/features.py` y el
scaler entrenado documentado en `docs/api/xai_y_reentrenamiento.md:23-26`.

**Lado IsolationForest** — de las 8 `ISOFOREST_FEATURE_COLS`, el churn solo movía columnas de conteo,
y las movía por debajo del piso de resolución:

- `n_events` tiene `scale_ = 1136.4`, así que **100 eventos de churn suprimidos = 0.088σ** — muy por
  debajo del `Z_SCORE_MINIMO = 1.0` de `explainability.py`. Es un no-efecto.
- `n_file_events`, `n_login_events` y `n_distinct_countries` no se tocan: `app_*` no pertenece a
  `FILE_EVENT_TYPES` ni a los tipos de login.
- `n_distinct_types` es **set-valued**: depende de la *presencia*, no de la cantidad. **Un** par
  `app_enabled`/`app_disabled` por día vale exactamente lo mismo que 90. Esto es lo que hace segura
  la coalescencia — y es la columna más sensible del escenario de demo.
- `type_entropy` es la única columna que el churn movía de verdad, y la movía **hacia** la media de
  entrenamiento: la masa de eventos concentrada en dos tipos bajaba la entropía del día. O sea el
  churn estaba **enmascarando**, no aportando.

**Lado LSTM** — acá el ruido es inequívoco:

- `type_changed` (`features.py:89`) tiene en la población de referencia media 0.99723 / std 0.05254
  (en CLUE-LDS dos eventos consecutivos casi siempre difieren de tipo). Pero `ProcessCollector.poll`
  emite primero *todos* los `app_enabled` y después *todos* los `app_disabled`, así que una ráfaga de
  churn es una corrida de tipos idénticos → `type_changed = 0`, **≈ z = -19**. Ese valor es un
  artefacto del orden de emisión del colector, no de nada que el usuario hizo.
- `time_delta_sec` queda clavado en el intervalo de sondeo (~1s) contra una referencia de media
  2785s.

**CLUE-LDS nunca vio esto.** En el dataset de entrenamiento `app_enabled` significa "una app de
Nextcloud fue habilitada": una acción humana deliberada y rara. El modelo de procesos de Chromium no
tiene análogo en ningún lado del dataset. El mapeo de `collectors.py:14-15` siempre fue una
aproximación documentada; la granularidad per-renderer-PID es el punto donde esa aproximación deja de
ser defendible. Coalescer a una señal por transición de nombre **restaura la granularidad que el
vocabulario entrenado realmente tiene**.

**Beneficio secundario**: `EVENTOS_RECURSO_SENSIBLE` (`hybrid_service.py`) excluye `app_*`, así que
el churn quemando `umbral_aprendizaje` era una pérdida **pura** — consumía el presupuesto de
aprendizaje y nunca podía beneficiarse de la excepción de recurso sensible.

---

## 4. Implementación

### `agent/config.py`

`DEFAULT_PROCESS_COALESCE_LIST = ("chrome.exe", "brave.exe", "firefox.exe", "msedge.exe",
"opera.exe", "vivaldi.exe")`, más el campo `process_coalesce_names` en `AgentConfig`, al lado de
`process_noise_denylist`. Sin flag CLI nueva: la denylist tampoco tiene una, se mantiene la simetría.

### `agent/collectors.py` — `ProcessCollector`

Firma nueva, keyword-only con default vacío:
`ProcessCollector(denylist, procesos, *, coalesce_names: tuple[str, ...] = ())`. **El default vacío
es byte-por-byte el comportamiento anterior.**

La lógica vive en `poll()`, **no** en `_snapshot()`. Razón: `_snapshot` devuelve `dict[pid, str]` y
ahí lo único que se puede hacer es *descartar* PIDs, lo que destruiría la cuenta necesaria para
detectar la transición 0→N. Dejar la denylist donde estaba da además la precedencia gratis: un nombre
en ambas listas nunca llega a `poll()`, así que **la denylist gana** — la detección de
`svchost.exe`-clase queda intacta, sin tocar una línea.

Estado, derivado del snapshot en cada poll (una sola fuente de verdad, sin contador paralelo que
pueda desincronizarse y dejar un nombre mudo para siempre):

- `_coalesce_activo: dict[str, str]` — nombre normalizado → nombre tal cual se observó. Sembrado
  desde el snapshot inicial en `__init__`.
- `_coalesce_zero_polls: dict[str, int]` — polls consecutivos con cuenta 0.

`dedup_key` para señales coalescidas: `proc_group:start:{nombre}` / `proc_group:end:{nombre}`.
Prefijo propio, mismo patrón que el `app_access:` ya existente — y hace las señales grepeables en el
log, que no es cosmético: `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md:117-124` registra
una sesión de diagnóstico entera perdida por no poder distinguir en el log qué colector había
emitido un `app_enabled`.

### Histéresis — el único riesgo que el diseño corrige en vez de documentar

`ProcessCollector._snapshot` se traga a propósito `psutil.Error`/`OSError` y descarta ese PID (ver su
comentario: es el sitio del crash real que motivó iterar bare sin `attrs=[...]`). Hoy eso cuesta 2
eventos basura indistinguibles del churn circundante. **Con coalescencia, si el fallo de lectura pega
sobre el ÚLTIMO PID del navegador, la cuenta va 1→0 y se fabrica un par
`app_disabled` + `app_enabled`** — "el usuario cerró y volvió a abrir el navegador", un hecho que
nunca ocurrió, y que aterriza justo sobre las transiciones que el diseño declara significativas.

Un evento inventado es peor que uno perdido en una herramienta de seguridad. Por eso
`COALESCE_ZERO_POLLS = 2`: se exige ausencia en 2 polls consecutivos antes de emitir `app_disabled`.
Absorbe también el caso "el navegador se reinicia entero entre dos polls".

### `agent/main.py`

Pasa `coalesce_names=cfg.process_coalesce_names` al construir `ProcessCollector`.
**`AppAccessCollector` no lo recibe**: la fidelidad per-PID sobre la allowlist de exfiltración
(7z/dropbox/filezilla/winscp) se preserva entera. Que `coalesce_names` sea un parámetro que solo
`ProcessCollector` acepta lo garantiza a nivel de firma, no de comentario.

---

## 5. Limitaciones conocidas (documentadas, no escondidas)

1. **Navegador ya abierto cuando arranca el agente**: la transición 0→N ocurrió antes de que el
   agente existiera, así que no hay `app_enabled`. Se mitiga sembrando `_coalesce_activo` desde el
   snapshot inicial, de modo que el cierre posterior **sí** emite `app_disabled`. Encuadre honesto:
   lo que se preserva es *"abrió el navegador durante la sesión monitoreada"*, que es la única
   versión del hecho que el agente puede afirmar. Vale notar que el comportamiento anterior tampoco
   daba "el usuario abrió el navegador" en ese caso — daba churn de renderers que se le parecía.
2. **Navegador con proceso de fondo persistente** (`msedge.exe` con startup boost, Chrome/Brave con
   "seguir ejecutando apps en segundo plano"): la cuenta nunca vuelve a 0, así que ese nombre queda
   mudo — **degenera al comportamiento de denylist para ese caso**. Es exactamente el resultado que
   la opción (a) producía siempre; acá es condicional a una configuración del navegador. Se documenta
   en vez de disimularse. Si molesta, la salida es sacar `msedge.exe` de la lista.
3. **No cubre el ruido de CLIs efímeras.** `git.exe`, `bash.exe`, `cmd.exe`, `tail.exe` siguen
   emitiendo per-PID. No pueden entrar a esta lista: para una CLI, cada invocación *es* un evento
   genuinamente distinto, no churn de un proceso ya corriendo. Ver los números de la sección 6.
4. **`cobertura` tarda más en llegar a `COBERTURA_COMPLETA`.** Se necesitan 50 eventos in-vocabulary
   para cerrar un chunk LSTM (`coverage.py`), y el churn era lo que empujaba a un usuario real hasta
   ahí. Post-cambio eso tarda más, y el lado LSTM queda fuera del score por más tiempo
   (`w_iso_efectivo` sigue en 1.0). Posición defendible — 50 eventos de churn de renderer eran
   cobertura de utilería, no cobertura — pero es un cambio de comportamiento real y queda escrito.
   **No afecta la demo**: `demo_exfil` no completa un chunk hoy tampoco (~31 eventos), llega a 'alto'
   vía `regla_piso` sobre `is_anomaly_iso`, que es independiente de cobertura.
5. **`python.exe` NO está en la lista y no debe agregarse.** El agente mismo corre como `python.exe`,
   así que su cuenta nunca baja a 0; y `scripts/demo_exfil.py::_lanzar_auxiliar()` lanza un
   `python.exe` efímero justo para aportar el par `app_enabled`/`app_disabled` sin el cual —
   según su propio docstring — el escenario no llega a nivel 'alto'. La regresión sería invisible:
   la demo simplemente dejaría de escalar. Hay un test que fija esto.

---

## 6. Medición

Script standalone en el scratchpad de la sesión, **no comiteado**, **sin ningún request HTTP** — no
toca API/Redis/Postgres. Mismo criterio que la medición del 09-09. No se levantó el agente real: la
pregunta es cuántas señales generan los colectores, y eso no requiere el stack arriba.

**Metodología pareada**: dos `ProcessCollector` reciben el **mismo** snapshot de
`psutil.process_iter()` en cada ciclo — uno con `coalesce_names=()` (statu quo) y otro con la lista
nueva. Entrada idéntica, así que la comparación no arrastra varianza entre corridas. Sondeo cada 1s
(`DEFAULT_POLL_INTERVAL_SEC`) durante **420.1s / 411 ciclos**.

| | statu quo | con coalescencia |
|---|---|---|
| Eventos totales | **49** | **41** |
| Eventos/min | 7.0 | 5.86 |
| Minutos para agotar `umbral_aprendizaje`=20 | **2.9** | **3.4** |

**Reducción global: 16.3%.** Ese número, solo, subvende el fix — y sobrevende el problema. El
desglose importa:

**Sobre la clase que el fix ataca** (nombres de la lista de coalescencia):

| proceso | statu quo | con fix |
|---|---|---|
| `firefox.exe` | 3 `app_enabled` + 3 `app_disabled` = 6 | 1 + 1 = **2** |
| `brave.exe` | 2 `app_enabled` + 2 `app_disabled` = 4 | **0** |
| **total navegador** | **10** | **2** |

**80% del ruido de navegador eliminado.** `brave.exe` cae a cero porque ya estaba abierto al arrancar
la medición: el estado se sembró como activo y nunca cerró del todo — la limitación 1 de arriba,
observada en vivo.

**Contaminación de la medición, declarada**: 29 de los 49 eventos (59%) provienen de la propia sesión
de Claude Code que estaba midiendo — `bash.exe` ×14, `python.exe` ×4, `git.exe` ×4, `Code.exe` ×3,
`tail.exe` ×2, `claude.exe` ×2. Es la misma limitación que la sesión del 09-09 declaró (`git.exe`),
acá peor. Descontando esa contaminación, el subconjunto restante va de **20 → 12 eventos, 40% de
reducción**.

**Limitaciones de esta medición**: una sola máquina, una sola corrida, contaminación conocida y
grande. Se reporta como refresco empírico pareado, no como benchmark definitivo. El número defendible
es el de la clase atacada (10 → 2), porque ahí la contaminación no participa.

**Observación lateral, sin acción**: aparecieron `BraveUpdate.exe` (×4) y `crashhelper.exe` (×2) —
procesos de la familia del navegador que **no** están en la lista. `crashhelper.exe` es de Firefox;
`BraveUpdate.exe` es el updater de Brave. No se agregaron: no hay evidencia de que su patrón sea
churn (parecen invocaciones discretas, más cerca de una CLI que de un renderer). Queda anotado por si
el autor quiere evaluarlos.

---

## 7. Verificación

- `python -m pytest agent/tests/ -q` → **47 passed** (eran 38; +9 de esta sesión).
- `python -m pytest api/tests/ -q` → **29 passed**, sin cambios — nada del lado API se movió.
- `scripts/run_regression_test.py` **no se corrió, a propósito**: no se tocó `hybrid_service.py`,
  `isoforest_service.py` ni `lstm_service.py`, que es lo que ese test cubre. Se deja constancia del
  razonamiento en vez de correrlo por reflejo.

### Tests agregados (`agent/tests/test_collectors_snapshot.py`)

Todos sobre el harness `_FakeProc` existente, sin procesos reales:

1. 0→N emite exactamente un `app_enabled`.
2. Churn intermedio (N→M con ambos >0) no emite nada.
3. N→0 emite exactamente un `app_disabled`, y no se repite.
4. Histéresis: desaparición de un solo poll no emite nada.
5. Nombres fuera de la lista conservan fidelidad per-PID en el mismo poll.
6. Precedencia: nombre en denylist **y** en coalesce → nunca emite.
7. Asimetría navegador-ya-abierto (limitación 1) — fija la limitación en vez de disimularla.
8. Forma del `dedup_key` coalescido.
9. `AppAccessCollector` no coalesce: 3 instancias siguen siendo 3 señales.
10. `python.exe` / `pythonw.exe` nunca en `DEFAULT_PROCESS_COALESCE_LIST`.

**Test preexistente corregido**: `test_process_collector_detecta_inicio_y_fin` usaba `chrome.exe`
como fixture de proceso *normal*. Con el default vacío el test pasaba igual — pero quedaba afirmando
comportamiento per-PID justo sobre un nombre que producción coalesce, o sea un test verde que
documenta lo contrario de lo que se despacha. Se renombró el fixture a `calc.exe` y se pasa
`coalesce_names=()` explícito, para que el test diga *por qué* espera per-PID.

---

## 8. Reversión

Trivial y sin migración: pasar `coalesce_names=()` en `agent/main.py` (o vaciar
`DEFAULT_PROCESS_COALESCE_LIST`) devuelve byte-por-byte el comportamiento anterior. Para revertir el
código entero: quitar el parámetro de `ProcessCollector.__init__`, los dos dicts de estado, el método
`_poll_coalesced` y los dos filtros `name.lower() not in self._coalesce` de `poll()`.

## 9. Archivos tocados

| archivo | cambio |
|---|---|
| `agent/config.py` | `DEFAULT_PROCESS_COALESCE_LIST` + campo `process_coalesce_names` |
| `agent/collectors.py` | `ProcessCollector`: param `coalesce_names`, estado, `_poll_coalesced`, docstring |
| `agent/main.py` | pasa el campo nuevo; comentario de por qué `AppAccessCollector` no lo recibe |
| `agent/tests/test_collectors_snapshot.py` | fixture corregido + 10 tests nuevos |
| `CLAUDE.md` | bullet de `ProcessCollector` actualizado (flujo de trabajo #7) |
