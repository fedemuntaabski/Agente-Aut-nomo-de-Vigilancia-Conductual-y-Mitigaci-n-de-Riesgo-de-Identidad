# Resumen sesión 2026-09-10 — 2 tareas independientes

**Rama**: `analysis/preguntas-migracion-aws`
**Nada commiteado**: todo queda en working tree para revisión del autor.
Sesión larga sin supervisión — las decisiones tomadas por criterio propio están marcadas y
justificadas abajo.

---

# TAREA A — Fix del ruido de navegador en modo `en_aprendizaje`

**Estado: implementado, tests verdes, medido.**
Detalle completo en `docs/general/fix_ruido_navegador_coalescencia_20260910.md`.

## Qué se decidió, y por qué

Se implementó una **tercera opción, propia**: una **lista de coalescencia**
(`DEFAULT_PROCESS_COALESCE_LIST`, `agent/config.py`), separada de la denylist existente y más blanda
que ella. **No mutea el navegador, lo colapsa**: un nombre en esa lista emite `app_enabled` solo en la
transición *no corría → corre* y `app_disabled` solo en *corre → dejó de correr*; el churn intermedio
de renderers no emite nada. Los nombres fuera de la lista conservan el comportamiento per-PID exacto
de antes, y la denylist se sigue aplicando primero (un nombre en ambas listas queda muteado, la
denylist gana — la detección de `svchost.exe`-clase quedó intacta, sin tocar una línea).

**Las otras dos opciones se descartaron:**

- **(a) meter navegadores en la denylist** — es el trade-off que el autor ya había rechazado (tapar
  señal legítima). El argumento decisivo entre (a) y la elegida es la **asimetría de los modos de
  falla**: con (a), un nombre mal escrito o faltante = señal muteada en silencio; con coalescencia,
  un nombre faltante = ruido como hoy. Falla hacia el statu quo, no hacia la pérdida.
- **(b) distinguir apertura de navegador vs. actividad adentro** — **imposible con los collectors
  existentes**, verificado en código, no asumido: el payload de un evento de proceso es únicamente
  `{"process": "<basename.exe>"}` (`EventFactory.build`), sin pid, cmdline, ruta ni título de ventana.
  El spawn de un renderer y el lanzamiento del navegador son literalmente el mismo evento en el cable.
  Requeriría leer `cmdline()` por proceso en cada ciclo **y** ampliar el contrato del evento —
  invariante marcada como frágil. Mecanismo nuevo grande para un problema de ruido.

También se descartó subir `umbral_aprendizaje`: no es un fix y toca un parámetro de negocio sin
evidencia (filosofía #4).

## La justificación que sostiene el cambio

Verificada contra `api/app/scoring/features.py` y el scaler entrenado
(`docs/api/xai_y_reentrenamiento.md:23-26`). El churn de navegador **no era señal en ningún lado**:

- **IsoForest**: solo movía columnas de conteo, por debajo del piso de resolución (`n_events` tiene
  `scale_=1136.4` → 100 eventos = 0.088σ, contra un `Z_SCORE_MINIMO=1.0`). `n_distinct_types` es
  set-valued: **un** par `app_enabled`/`app_disabled` por día vale lo mismo que 90 — esto es lo que
  hace segura la coalescencia. `type_entropy` era la única columna que se movía de verdad, y se movía
  **hacia** la media de entrenamiento: el churn estaba *enmascarando*, no aportando.
- **LSTM**: ruido inequívoco. Una ráfaga de churn emite tipos idénticos consecutivos, así que
  `type_changed` cae a 0 ≈ **z = -19** contra una referencia de media 0.997 — artefacto del orden de
  emisión del colector, no de nada que el usuario hizo.
- **CLUE-LDS nunca vio esto**: en el dataset de entrenamiento `app_enabled` es "una app de Nextcloud
  fue habilitada", acción humana rara y deliberada. El modelo de procesos de Chromium no tiene
  análogo. Coalescer restaura la granularidad que el vocabulario entrenado realmente tiene.

## Un riesgo que el diseño corrige (histéresis)

`ProcessCollector._snapshot` se traga a propósito `psutil.Error`/`OSError` y descarta ese PID. Hoy eso
cuesta 2 eventos basura indistinguibles del churn. **Con coalescencia, un fallo de lectura sobre el
ÚLTIMO PID del navegador fabricaría un par `app_disabled`+`app_enabled`** — un hecho que nunca
ocurrió, aterrizando justo sobre las transiciones que el diseño declara significativas. Un evento
inventado es peor que uno perdido en una herramienta de seguridad. Por eso `COALESCE_ZERO_POLLS = 2`:
se exige ausencia en 2 polls consecutivos antes de emitir el cierre.

## Medición (pareada, misma entrada)

Script standalone en scratchpad, **no comiteado**, **sin ningún request HTTP**. Dos
`ProcessCollector` reciben el **mismo** snapshot de `psutil.process_iter()` por ciclo — uno statu quo,
otro con la lista nueva —, así la comparación no arrastra varianza entre corridas. 420.1s, 411 ciclos.

| | statu quo | con coalescencia |
|---|---|---|
| Eventos totales | **49** | **41** |
| Eventos/min | 7.0 | 5.86 |
| Min. para agotar `umbral_aprendizaje`=20 | **2.9** | **3.4** |

Reducción global **16.3%** — pero ese número subvende el fix y sobrevende el problema. Sobre la clase
que el fix ataca: `firefox.exe` 6 → 2 y `brave.exe` 4 → 0, o sea **10 → 2 eventos, 80% del ruido de
navegador eliminado**. (`brave.exe` cae a cero porque ya estaba abierto al arrancar: es la limitación
1 de abajo, observada en vivo.)

**Contaminación declarada**: 29 de los 49 eventos (59%) vienen de la propia sesión de Claude Code que
estaba midiendo — `bash.exe` ×14, `python.exe` ×4, `git.exe` ×4, `Code.exe` ×3, `tail.exe` ×2,
`claude.exe` ×2. Es la misma limitación que declaró la sesión del 09-09, acá peor. Descontándola, el
resto va de 20 → 12 (40%). Una sola máquina, una sola corrida: refresco empírico pareado, no
benchmark. El número defendible es el de la clase atacada, porque ahí la contaminación no participa.

## Limitaciones documentadas, no escondidas

1. **Navegador ya abierto al arrancar el agente** → no hay `app_enabled` (la transición ocurrió
   antes). Mitigado sembrando el estado del snapshot inicial, así el cierre posterior **sí** emite.
   Lo que se preserva es "abrió el navegador *durante la sesión monitoreada*". Vale notar que el
   comportamiento anterior tampoco daba ese hecho: daba churn que se le parecía.
2. **Navegador con proceso de fondo persistente** (`msedge.exe` con startup boost) nunca vuelve a
   cuenta 0 → ese nombre queda mudo, degenerando a denylist para ese caso.
3. **No cubre CLIs efímeras** (`git.exe`, `bash.exe`, `cmd.exe`): para una CLI cada invocación *es* un
   evento distinto, no churn. No pueden entrar a esta lista.
4. **`cobertura` tarda más** en llegar a `COBERTURA_COMPLETA` (50 eventos in-vocabulary por chunk
   LSTM). Defendible — eran 50 eventos de churn, cobertura de utilería — pero es un cambio de
   comportamiento real. **No afecta la demo**: `demo_exfil` no completa un chunk hoy tampoco y llega a
   'alto' vía `regla_piso`, que es independiente de cobertura.

## Riesgo que se detectó y se evitó

La generalización obvia del diseño (colapsar **todos** los procesos por nombre) **habría roto la
demo en silencio**: `scripts/demo_exfil.py::_lanzar_auxiliar()` lanza un `python.exe` efímero para
aportar el par `app_enabled`/`app_disabled` sin el cual —según su propio docstring— el escenario no
llega a nivel 'alto', y el agente mismo corre como `python.exe`, así que la cuenta nunca baja a 0. Por
eso la lista es **opt-in y acotada a navegadores**, y hay un test que fija que `python.exe` nunca
entre.

## Verificación

- `python -m pytest agent/tests/ -q` → **47 passed** (eran 38; +9 nuevos).
- `python -m pytest api/tests/ -q` → **29 passed**, sin cambios.
- `scripts/run_regression_test.py` **no se corrió, a propósito**: cubre
  `hybrid_service`/`isoforest_service`/`lstm_service`, ninguno tocado. Se deja constancia del
  razonamiento en vez de correrlo por reflejo.
- **Test preexistente corregido**: `test_process_collector_detecta_inicio_y_fin` usaba `chrome.exe`
  como fixture de proceso *normal*. Pasaba igual con el default vacío, pero quedaba siendo un test
  verde que afirma comportamiento per-PID sobre un nombre que producción coalesce. Renombrado a
  `calc.exe`, con `coalesce_names=()` explícito.

---

# TAREA B — Diagnóstico adicional de preparación AWS (solo lectura)

**Estado: completo.** Documento nuevo:
`docs/general/diagnostico_preparacion_aws_gaps_20260910.md`. Preguntas nuevas agregadas al Grupo B de
`docs/general/preguntas_abiertas_migracion_aws_20260905.md` como ítems **12 a 17**, en el formato
existente (lista ordenada plana, continuación con 4 espacios, forma "Dado que `<hecho + file:line>` —
¿opción A, B o C? `<consecuencia si no se decide>`").

**Restricción respetada sin excepciones**: cero cambios de infraestructura, cero credenciales, cero
requests externos. **No se corrió ningún build** — `npm run build` escribe `frontend/dist/`, así que lo
que dependía de eso se reporta explícitamente como *no verificado* en vez de asumirse.

Se leyeron los 6 documentos previos antes de escribir (los 5 pedidos más
`diagnostico_mejoras_rendimiento_escalabilidad_seguridad_aws_20260909.md`, que es donde vive
realmente el hallazgo 4.1 sobre `iam_mock/` — no estaba en `resumen_sesion_3_tareas_20260909.md`).
El documento nuevo abre con una sección "Alcance y qué NO se repite" que enumera lo ya cubierto.

## Hallazgos nuevos, por severidad

**Alta:**

- **1.1 — la imagen `Dockerfile.api` no puede arrancar.** `artifacts.py:20` calcula
  `REPO_ROOT = parents[3]`, pero el Dockerfile hace `COPY api/ .` sobre `WORKDIR /app`, así que dentro
  de la imagen `parents[3]` resuelve a `/` y `SCRIPTS_DIR`/`FEATURE_DIR`/`SCORE_HIBRIDO_MODEL_DIR`
  apuntan a rutas inexistentes. Falla **antes** del `lifespan`, en el `import _audit_common` de
  `artifacts.py:25`. El compose lo tapa con un bind mount del árbol de fuentes, mecanismo sin
  equivalente en AWS. Es distinto del gap ya documentado sobre dónde viven los artifacts: acá la
  imagen no arranca **ni siquiera con los artefactos presentes**. Bloquea cualquier prueba real.
- **3.1 — un build sin `VITE_API_URL` no falla y produce una app en pantalla en blanco.**
  `client.ts:4` hace `(import.meta.env.VITE_API_URL as string).replace(...)` a nivel de módulo, sin
  default ni assert; `frontend/.env` está gitignoreado, así que un checkout limpio de CI no lo tiene.
  La asimetría es la contraria a la deseable: la variable *peligrosa* (`VITE_SCORING_ADMIN_KEY`)
  degrada con elegancia, la *necesaria* rompe todo.
- **6.1 — `SUPABASE_DB_URL` ausente es completamente silencioso.** La API arranca bien, sirve
  `POST /eventos` con 200, y `/health` devuelve 200 `"status": "healthy"` (porque Postgres no entra en
  la expresión de estado). Únicas señales: un flag en el body y un traceback por evento. El fallo de
  configuración más peligroso de la migración: el sistema *parece* andar y pierde todo el historial.
- **4.1 — `/health` devuelve 200 siempre, incluso `degraded`.** Los health checks de ALB/ECS son por
  código de estado: marcarían el target como sano con Redis caído y los modelos sin cargar. Tal como
  está es un liveness probe que siempre dice que sí. `SCORING_FAKE_REDIS=1` también da `healthy`.

**Media:** 1.2 (dependencia de `.env` en paths fijos, ausencia silenciosa — con la buena noticia de
que las env vars reales le ganan al archivo, así que inyectar por task-definition funciona bien);
2.1/2.2/2.3 (logging plano sin nivel configurable, dos formatos intercalados en el mismo stdout,
access log que atribuiría todo al balanceador, y cero request id — con el detalle de que el camino
400 de `POST /eventos` **no loguea nada**); 3.2 (URL del backend congelada en el bundle: promover
staging→producción exige rebuild) y 3.3 (`dist/` en disco es 8 días más viejo que el código, y `dev`
nunca corre el `tsc -b` que el build sí corre, con `noUnusedLocals`/`noUnusedParameters` activos);
4.2/4.3 (`/health` hace 2 queries a Postgres por llamada, una de ellas un `COUNT` sobre una tabla sin
retención, y es el único endpoint sin auth); 5.1 (**zona horaria**, abajo) y 5.2 (N instancias = N
schedulers sin lock); 6.2 (`REDIS_URL` con default a localhost disfraza "no configurado" de "no
conecta") y 6.3 (`SCORING_ADMIN_KEY=""` desactiva la auth igual que si faltara).

**Baja-media:** 3.4 (`base` sin configurar fija el deploy a la raíz del dominio; ninguna política de
caché declarada); 6.4 (el token de servicio de Keycloak se cachea en el Redis compartido, y rotar el
secret no lo invalida).

## Dos confirmaciones que conviene tener escritas en positivo

- **2.4** — el camino de scoring **no escribe nada al filesystem**: los nueve `open(...)` de
  `artifacts.py` son de lectura, no hay temporales ni exports ni matplotlib. Genuinamente
  container-friendly.
- **4.4** — la app **no sirve tráfico antes de cargar los artefactos**: todo lo previo al `yield` del
  lifespan corre antes de que uvicorn acepte conexiones. No hace falta un `/ready`; el ciclo de
  lifespan ya es la señal.
- **6.5** — la distinción lazy/import-time de `os.getenv` **no ayuda a rotar secrets en AWS**: no hay
  forma de cambiar el entorno de un proceso vivo en ECS, así que toda rotación es un reemplazo de
  task. Conclusión contraintuitiva que evita un refactor inútil.

## Hallazgo propio que no venía en el pedido

**5.1 — la ventana horaria de reentrenamiento se interpreta en hora local del proceso.**
`reentrenamiento_scheduler.py:151` pasa `datetime.now()` naive a `debe_reentrenar()`. En un contenedor
UTC, una `ventana_horaria` `"22:00-02:00"` pensada en hora argentina se corre **3 horas**, en
silencio.

Lo importante es el **alcance acotado, verificado**: afecta *solo* al scheduler. El camino de scoring
está a salvo — `features.py:38` convierte el `time` del evento a UTC explícitamente y `schemas.py:42`
usa `datetime.now(timezone.utc)` —, así que el cierre de día, `historial_scores` y el decay **no se
desplazan**. Se deja escrito precisamente porque la conclusión intuitiva ("la zona horaria está rota
en todos lados") sería falsa.

## Orden sugerido para atacarlo

1. **1.1** — desbloquea todo lo demás, independiente de cualquier decisión de arquitectura.
2. **6.1 + 6.3 + 4.1 en una sola sesión** — son la tríada "el sistema parece sano y no lo está", y
   ninguno exige decidir arquitectura.
3. **3.3** — correr `npm run build` una vez a mano; barato y elimina la incógnita que bloquea el
   diseño de cualquier pipeline.
4. **3.1** — una línea que convierte una pantalla en blanco en producción en un error legible.
5. **2.3** — middleware de request id: mejor relación valor/esfuerzo de observabilidad, sin
   dependencias nuevas.
6. **3.2 + CORS** — decidir mismo-origen vs. dominios separados **antes** de construir el primer
   artefacto de deploy (si la API va al mismo origen, ambos se cierran sin código nuevo).

---

# Archivos tocados

| archivo | estado | tarea |
|---|---|---|
| `agent/config.py` | modificado | A — `DEFAULT_PROCESS_COALESCE_LIST` + campo en `AgentConfig` |
| `agent/collectors.py` | modificado | A — `ProcessCollector`: `coalesce_names`, estado, `_poll_coalesced` |
| `agent/main.py` | modificado | A — wiring; `AppAccessCollector` deliberadamente sin el parámetro |
| `agent/tests/test_collectors_snapshot.py` | modificado | A — fixture corregido + 10 tests nuevos |
| `CLAUDE.md` | modificado | A — bullet de `ProcessCollector` actualizado (flujo de trabajo #7) |
| `docs/general/fix_ruido_navegador_coalescencia_20260910.md` | **nuevo** | A — documento de la decisión |
| `docs/general/diagnostico_preparacion_aws_gaps_20260910.md` | **nuevo** | B — diagnóstico |
| `docs/general/preguntas_abiertas_migracion_aws_20260905.md` | modificado | B — ítems 12-17 en Grupo B |
| `docs/general/resumen_sesion_2_tareas_20260910.md` | **nuevo** | este archivo |

Las dos tareas son independientes y separables al commitear: A toca `agent/` + `CLAUDE.md` + su doc;
B toca solo `docs/`.

**Nada commiteado**, según lo pedido.
