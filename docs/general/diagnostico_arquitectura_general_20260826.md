# Diagnóstico crítico de arquitectura general (post-50%, 2026-08-26)

Rama `analysis/arquitectura-general`, desde `analysis/rms-personal-risk`. Diagnóstico puro, sin
cambios de código — cero archivos tocados bajo `api/`, `agent/`, `frontend/`, `scripts/`. Disparado
por 4 preguntas concretas del autor antes de seguir sumando funcionalidad post-50%: topología real
vs. documentada, si separar repos es un problema real hoy, si el planteo IsoForest+LSTM tiene base
más allá de "dos técnicas distintas", y un mapeo completo del cálculo de risk score buscando otros
puntos del mismo tipo que el hallazgo del RMS en `personal_risk_percentile`
(`docs/general/diagnostico_rms_personal_risk.md`, rama previa).

Metodología: 3 agentes de exploración de código en paralelo (read-only), uno por pregunta 1/2/4,
más análisis propio para la pregunta 3 a partir de evidencia ya existente en el repo. Todas las
citas son `archivo:línea` verificadas contra código real, no contra documentación de arquitectura
(mismo criterio que `docs/api/hallazgos_api_2.md`).

## 1. Resumen ejecutivo

| # | Hallazgo | Impacto | Evidencia |
|---|---|---|---|
| 1 | El piso (`regla_piso`) no sobrevive al decay entre días — solo relabela la etiqueta del evento actual, el ancla numérica que decae mañana es el promedio pre-piso | **Alto** | Confirmado por lectura de código (§5.A) |
| 2 | Ninguna constante del score híbrido salvo `vida_media_dias` (parcial) tiene calibración empírica: `w_iso=0.5`, umbrales 40/70/90, nivel de `regla_piso`, percentil-95 LSTM, `W_PERSONAL_MAX=0.7` | **Alto** (afecta todo el pipeline) | Ya confirmado, `docs/api/hallazgos_api_2.md` §3 + esta sesión (§5) |
| 3 | Sesgo RMS en `personal_risk_percentile`: ~23% de días normales con percentil personal >66, concentrado en usuarios inmaduros (mediana 79-80 en 3-5 días de historial) | **Alto**, medido a escala de población real | Confirmado con datos, `docs/general/diagnostico_rms_personal_risk.md` (rama previa) |
| 4 | `w_personal` (peso del blend personal) se calcula sobre `total_events` general, desacoplado de qué tan sólido es el Welford que en realidad pondera | **Medio** | Confirmado por lectura de código (§5.B) |
| 5 | Asimetría de tasa base entre los dos triggers del piso: IsoForest top 2% vs. LSTM top 5%, mismo peso en el OR | **Medio** | Confirmado por lectura de código (§5.C) |
| 6 | Topología documentada vs. real | **Ninguno** — ya resuelto en toda la documentación existente | Confirmado (§2) |
| 7 | Separar agente/API/frontend en repos distintos | **Ninguno hoy** — sin evidencia de dolor real, preocupación prematura | Confirmado (§3) |
| 8 | Combinación IsoForest+LSTM sin evidencia de complementariedad real (vs. redundancia) | **Medio**, sin confirmar — evidencia indirecta apunta a complementariedad plausible, pero falta la métrica directa | Plausible sin confirmar (§4) |

Lectura general: la arquitectura de separación de responsabilidades (PEP/PDP, capas del repo) está
sólida y no muestra síntomas de necesitar cambio estructural. El problema real y recurrente está en
la **capa de constantes de negocio del score híbrido** — un patrón que se repite en al menos 5 puntos
distintos del pipeline (ítems 1-5), no solo en el caso puntual del RMS que disparó esta revisión.

## 2. Topología real vs. documentada

Veredicto: **consistente, sin hallazgo nuevo.**

Todo corre nativo: `uvicorn app.scoring.main:app --port 8001` en `api/`, `npm run dev` en
`frontend/`, agente vía `python -m agent.main --uid <uid> --country <cc>` o como Windows Scheduled
Task (`scripts/install_agent_task.ps1`). Redis y Postgres no son locales ni contenedores — son
servicios remotos (Upstash `rediss://`, Supabase vía Session Pooler), confirmado en
`docs/general/diagnostico_estado_real_20260825.md:208-211` y
`docs/general/verificacion_redis_real_y_demo_pfi.md:34-48`. `docker_config/docker-compose.yml`
existe pero está roto (variable `VITE_SCORING_API_KEY` retirada del código en vez de
`VITE_SCORING_ADMIN_KEY`, paths de artefactos rotos dentro del container) y **cada documento que lo
menciona ya lo señala así, explícitamente**:

- `docs/api/arquitectura_api.md:685-711` — 3 hallazgos de Docker documentados como no resueltos.
- `docs/frontend/arquitectura_frontend.md:182-190,697-705` — identifica el bug exacto de la variable.
- `docs/agente/arquitectura_agent.md:725-759` — confirma que el agente nunca se containeriza.
- `docs/general/puntos_criticos_demo.md:32-34` — cita textual: *"Docker roto. No se usa en la demo,
  todo corre local. Aclarar que es una decisión de alcance conocida, no algo que se esconde."*

No se encontró ningún documento de arquitectura que presente Docker como camino de despliegue
primario o activo — el README raíz lo lista como opción secundaria sin afirmar que funcione. La
discrepancia que originalmente motivaba esta pregunta ya no existe: fue corregida en sesiones
anteriores (ver `CLAUDE.md`, sección "Restricciones y limitaciones conocidas", "Docker
deprioritizado"). No hay acción pendiente acá.

## 3. Separación de repos

Veredicto: **separar agente/API/frontend en repos distintos hoy sería una optimización prematura —
no hay evidencia de dolor real causado por el monorepo.**

Evidencia contra la separación (evaluada, no intuida):

- **Cero código o tipos compartidos entre los 3 candidatos.** `agent/` y `api/` no se importan
  mutuamente. `api/` y `frontend/` no comparten ningún schema — el único acoplamiento ahí es un
  contrato *implícito* no verificado (`frontend/src/types/schemas.ts:133-137` asume defaults del
  modelo Pydantic del backend sin ningún tipo compartido, ya señalado como riesgo en
  `docs/frontend/arquitectura_frontend.md:732-735`). Separar repos no arregla ni empeora ese riesgo
  — el problema es la falta de contrato tipado, no dónde vive el código.
- **Manifiestos de dependencias 100% independientes**, sin overlap ni conflicto:
  `agent/requirements.txt` (3 deps), `api/requirements.txt` (stack ML pesado), `frontend/package.json`
  (React/Vite). Ya están desacoplados en la práctica aunque compartan repo.
- **Git log de los últimos 30 commits**: un solo commit (el scaffold inicial) toca los 3 subsistemas
  a la vez. El resto de los commits está scoped a un solo subsistema (`api`: 15/30, `frontend`: 7/30,
  `agent`: 3/30) más `docs/`. No hay señal de que el desarrollo diario sufra por compartir repo.
- **Cero menciones en `docs/` de fricción real atribuida al monorepo** — "monorepo" solo aparece
  como etiqueta descriptiva en `README.md:3,21`, nunca en un log de sesión quejándose de deploy
  friction, mismatch de versiones, o contaminación cruzada accidental.
- **No hay CI/CD** (confirmado, sin `.github/workflows`) — que es justamente el escenario donde
  separar repos suele pagar dividendos (pipelines independientes por servicio). Sin CI, ese
  beneficio no aplica hoy.

El acoplamiento cruzado real que sí existe está en otro par de carpetas, no en las 3 candidatas a
separación: `scripts/` importa `agent.*` directamente en 9 archivos (ej.
`scripts/simulator.py:46`), y `api/app/scoring/artifacts.py:20-26` importa `_audit_common.py`/
`_score_common.py` desde `scripts/` para no duplicar las fórmulas de scoring. Si algún día se separan
repos, ese es el acoplamiento que habría que resolver primero (probablemente empaquetando
`_score_common`/`_audit_common` como librería compartida) — separar `agent/`/`api/`/`frontend/` no
lo toca.

**Conclusión**: mantener el monorepo. Revisar esta decisión solo si aparece evidencia nueva concreta
(ej. se necesita desplegar `api/` con cadencia distinta a `frontend/`, o se suma un segundo consumidor
de la API que no debería ver el código del agente).

## 4. Planteo del sistema de IA (IsoForest + LSTM)

Veredicto: **la combinación tiene una justificación de dominio razonable (dos tipos de anomalía
distintos), pero no hay evidencia directa de que ambos modelos aporten señal independiente — la
evidencia disponible es indirecta y compatible tanto con complementariedad real como con redundancia
parcial no medida.**

A favor de la combinación (evidencia real):

- **Feature sets sin solape**: IsoForest consume 8 features agregadas por día
  (`n_events, n_distinct_types, n_distinct_countries, n_file_events, n_login_events, avg_hour,
  off_hours_ratio, type_entropy` — `features.py:25-28`); LSTM consume 8 features por evento en
  ventana de secuencia (`type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec,
  country_changed, type_changed` — `features.py:19-22`). Cero columnas compartidas literalmente,
  y capturan fenómenos distintos por diseño: comportamiento agregado del día vs. patrón temporal de
  secuencia de eventos. Esto es una separación de dominio real, no cosmética.
- **`regla_piso` tiene una justificación estadística válida para el mecanismo** (no para el nivel):
  el argumento de `Fase6_score_hibrido.ipynb` cell 29 de que un promedio ponderado de dos variables
  ~uniform(0,100) da una distribución triangular que diluye señales extremas de un solo modelo es
  matemáticamente correcto (estadística de orden) — justifica por qué *conviene* tener un mecanismo
  de piso más allá del promedio simple, independientemente de qué modelos se combinen.

En contra / sin resolver:

- **Asimetría de cobertura de eventos entre modelos**: IsoForest ve todo evento entrante sin filtro
  (`DailyAggregateAccumulator.add_event`, `features.py:116-131`); LSTM descarta silenciosamente
  eventos cuyo `type` cae fuera del vocabulario de 44 tipos entrenado (`type_encoded=None` → drop,
  `lstm_service.py:33-34`). Los dos modelos no ven el mismo stream — ya documentado como hallazgo en
  `docs/api/hallazgos_api_2.md` §2, no confirmado como bug pero sí como asimetría real.
  Adicionalmente, el trigger de anomalía de cada lado usa un umbral de tasa base distinto (2% IsoForest
  vs. 5% LSTM — ver §5.C), lo que hace más probable que el piso se dispare por el lado LSTM.
- **`w_iso=0.5` no tiene respaldo empírico de que el punto medio sea el óptimo.** El sweep ya
  corrido (`docs/api/hallazgos_api_2.md` §3, "sweep w_iso") muestra que la separación
  anómalos/normales crece monótonamente con `w_iso` en `[0.3, 0.7]` — pero el propio criterio de
  "anómalo" usado para medir esa separación es `is_anomaly_iso OR is_anomaly_lstm_user`, que depende
  circularmente de IsoForest. No hay una métrica externa e independiente que compare cuánto aporta
  cada modelo.
- **No existe, en ningún doc ni sesión relevada, un análisis de correlación entre el output de
  `risk_score_iso` y `lstm_risk_user`** (no confundir con el análisis de correlación *entre features
  de un mismo lado* hecho en `docs/general/sesiones_48.md:24-31`, que es un insumo distinto). Esa es
  la métrica que respondería directamente "¿un modelo es redundante del otro?" — si estuvieran
  fuertemente correlacionados a nivel de score final, el ensamble aportaría menos de lo que el diseño
  asume; si no, refuerza la justificación de dominio. **Gap de evidencia, no un hallazgo confirmado
  en ningún sentido** — no se puede afirmar hoy que uno de los dos "aporte poco", solo que nadie lo
  midió todavía.
- **Ausencia de baseline personal real hasta CU-03/Fase 2a** significa que, durante la mayor parte
  del desarrollo del sistema (y para el 64% de la población real que nunca acumula historial
  suficiente — `docs/general/diagnostico_rms_personal_risk.md` §3), el "riesgo" de cada modelo es
  puramente poblacional, sin ajuste individual — otro motivo por el que ambos modelos podrían estar
  más correlacionados de lo esperado (ambos reaccionan a desviaciones de la misma población general,
  no de la línea base del individuo).

**Recomendación de evidencia, no de cambio**: antes de decidir si el ensamble está bien planteado,
correr un análisis puntual (post-alcance de esta sesión) de correlación de Pearson/Spearman entre
`risk_score_iso` y `lstm_risk_user` sobre la población real de test (mismos parquets ya usados en
`docs/api/hallazgos_api_2.md`) — es una consulta de una tarde, no requiere reentrenar nada, y cerraría
el gap de evidencia real que hoy hace esta pregunta "plausible sin confirmar" en vez de "confirmado".

## 5. Mapa de risk score end-to-end

Pipeline completo, evento → `accion_id` (11 pasos). Cada constante/fórmula, con veredicto de
evidencia empírica:

| Paso | Qué hace | Constante/fórmula | Evidencia empírica |
|---|---|---|---|
| 1. Ingest | `process_event` → `update_state` (WATCH/MULTI/EXEC) | — | n/a, mecanismo puro |
| 2. Fold-in de cierre de día | Decay del score de ayer hacia el ancla híbrida | `vida_media_dias=3.0`, `w_t=1-0.5^(Δdías/vida_media_dias)` | **Parcial** — mediana real de gap (3.0 días) pero selección final entre candidatos fue eyeballing sobre 2 usuarios (ya conocido) |
| 3-4. IsoForest | Agregado diario → `decision_function`/`predict` → percentil rank-based | `contamination=0.02` (hardcoded en el modelo entrenado) | Sin sweep de sensibilidad a `contamination` |
| 5. LSTM | Buffer de 50 eventos → reconstruction error → percentil | `LSTM_USER_PERCENTIL_PISO=95.0` | **Sin calibración** — comentario propio del notebook dice "ajustable", nunca re-derivado (ya conocido) |
| 6. Percentil personal (ambos lados) | Welford z-score → RMS → CDF dos colas | — | **Sesgo confirmado con datos de población** — ver `docs/general/diagnostico_rms_personal_risk.md` |
| 7. Blend con personal | `w_p·personal + (1-w_p)·poblacional` | `W_PERSONAL_MAX=0.7`, `N_MIN=20` | **Sin calibración empírica**, admitido explícitamente en `hybrid_service.py` |
| 8. Combinación ponderada | Promedio ponderado iso/lstm (solo con cobertura completa) | `w_iso=0.5` | **Sin calibración empírica** — sweep circular, ver §4 |
| 9. Fold-in provisional | Decay aplicado al score combinado del día | mismo `vida_media_dias` | Igual que paso 2 |
| 10. Nivel + piso | Umbrales + `regla_piso` OR | Umbrales `40/70/90`, `nivel_minimo="alto"` | **Sin ninguna calibración empírica** (ya conocido, `hallazgos_api_2.md` §3) |
| 11. Acción | Overrides (recurso sensible, usuario nuevo) → mapeo `nivel→accion_id` | — | Mecanismo, no estadística |

**3 hallazgos nuevos en esta sesión**, distintos del RMS y de las constantes ya auditadas:

**5.A — El piso no sobrevive al decay, solo la etiqueta.** `assign_nivel_con_piso`
(`hybrid_service.py:283-286`) relabela únicamente el `nivel_sugerido` del evento actual. El score
numérico que se persiste como ancla para el decay del día siguiente
(`hybrid_service.py:275-280`) es el promedio ponderado **pre-piso** — no un valor "corregido" hacia
arriba para reflejar que el piso activó. Ejemplo concreto: si el blend numérico da 30 pero
`is_anomaly_iso` o `is_anomaly_lstm_user` disparó, el evento se muestra como "alto" (correcto, por
diseño), pero el ancla que decae mañana arranca desde 30, como si no hubiera pasado nada. El
propósito declarado del piso — "si cualquiera de los dos modelos marca anomalía de forma
independiente, el nivel nunca puede quedar por debajo de alto" (`CLAUDE.md`, glosario) — se cumple
solo para la visualización del evento puntual, no como memoria persistente del sistema. Esto es
estructuralmente distinto del bug del RMS (que es una fórmula mal aplicada) — acá la fórmula está
bien aplicada, pero el mecanismo de piso tiene un alcance más acotado del que su descripción sugiere.

**5.B — `w_personal` se calcula sobre una señal más gruesa que el baseline que en verdad pondera.**
`_peso_personal(total_events)` (`hybrid_service.py:65-72`) usa `state.total_events`, que se
incrementa con **todo** evento recibido (`hybrid_service.py:157`). Pero el Welford que ese peso
pondera se congela ante cualquier evento marcado anómalo por cualquiera de los dos modelos
(`personal_baseline_service.py:38-39`, mecanismo anti-self-poisoning) y, del lado LSTM
específicamente, solo se actualiza cuando `type_encoded is not None` (`hybrid_service.py:228-229`)
— un subconjunto de eventos más chico que `total_events`. Consecuencia: un usuario puede acumular
suficiente `total_events` para que `w_personal` llegue a su techo (`W_PERSONAL_MAX=0.7`) mientras el
Welford que ese 0.7 de peso multiplica sigue siendo delgado o desactualizado, en particular del lado
LSTM. Es un segundo canal de inestabilidad por `n` chico, distinto del ya documentado en
`_rms_percentile` (que es sobre la fórmula de agregación, no sobre qué gobierna el peso del blend).

**5.C — Asimetría de tasa base entre los dos triggers "independientes" del piso.** `is_anomaly_iso`
está calibrado al top ~2% de la población (`contamination=0.02`, heredado del modelo entrenado); 
`is_anomaly_lstm_user` está calibrado al top 5% (`LSTM_USER_PERCENTIL_PISO=95.0`,
`lstm_service.py:20`). Ambos alimentan el mismo `OR` en `regla_piso`
(`config_score_hibrido.json`, condición `is_anomaly_iso OR is_anomaly_lstm_user`), tratados
implícitamente como señales equivalentes — pero, con tasas base distintas, el lado LSTM tiene
~2.5x más probabilidad de ser el que dispare el piso en cualquier evento dado. No es necesariamente
incorrecto (podría ser intencional que el LSTM sea más sensible), pero no hay ningún documento que
declare esa asimetría como decisión consciente — se lee como un efecto secundario no discutido de
heredar el percentil 95 "ajustable" sin re-derivarlo (mismo patrón de constante-sin-evidencia que el
resto del pipeline).

## 6. Priorización final

| Hallazgo | Impacto | Fuerza de evidencia | Acción sugerida |
|---|---|---|---|
| RMS sesgado en `personal_risk_percentile` | Alto | **Confirmado con datos** de población real (908 uids) | Ya documentado con recomendación propia en rama previa — no requiere trabajo adicional de esta sesión |
| Piso no persiste al decay (5.A) | Alto — contradice el propósito declarado del mecanismo | **Confirmado** por lectura de código | Evaluar si el ancla debería reflejar el nivel post-piso, no el score pre-piso — requiere decisión de diseño explícita antes de tocar código |
| `w_iso`, umbrales 40/70/90, nivel de `regla_piso`, percentil-95 LSTM sin calibración empírica | Alto (afecta el número final en todo evento) | **Confirmado**, ya auditado en `hallazgos_api_2.md` §3 | Sin evidencia nueva para recalibrar — sigue como deuda documentada, no accionable sin un sweep no-circular |
| `w_personal` desacoplado del `n` real del baseline que pondera (5.B) | Medio | **Confirmado** por lectura de código | Considerar ponderar por el `n` real de cada lado en vez de `total_events` global — mismo tipo de fix evaluado (y descartado por ser algebraicamente inerte del lado ISO) para el RMS; acá sí aplicaría porque es un mecanismo distinto |
| Asimetría de tasa base IsoForest/LSTM en el piso (5.C) | Medio | **Confirmado** por lectura de código | Decisión de negocio: ¿el LSTM debería ser más sensible a propósito, o convendría igualar tasas base (ej. ambos al 2% o ambos al 5%)? Requiere al autor, no es un bug técnico |
| Redundancia/complementariedad real entre IsoForest y LSTM | Medio | **Plausible sin confirmar** — falta la métrica directa (correlación de outputs) | Correr análisis de correlación `risk_score_iso` vs. `lstm_risk_user` sobre datos de test ya existentes — tarea acotada, cierra el gap de evidencia |
| Topología Docker vs. real | Ninguno | Resuelto, ya documentado en todo el árbol de docs | Ninguna |
| Separar repos agente/API/frontend | Ninguno hoy | Confirmado con evidencia (git log, dependencias, ausencia de fricción documentada) | Mantener monorepo; revisar solo si aparece necesidad real de cadencias de deploy independientes |

**Nota metodológica**: siguiendo el mismo estándar aplicado al RMS, ningún hallazgo de esta lista fue
convertido en código — es diagnóstico puro. Los ítems marcados "Confirmado por lectura de código" son
más débiles en evidencia que el RMS (que tiene además una medición cuantitativa de impacto a escala
de población) — se recomienda, si se prioriza alguno de los ítems 5.A/5.B/5.C para arreglar, repetir
el mismo ejercicio de medición de impacto real antes de tocar la fórmula, no solo confirmar el
mecanismo por lectura de código.
