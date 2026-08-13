# Análisis de sistema completo — post entrega 50% (CU-04, cold-start)

**Fecha:** 2026-08-10
**Tipo:** relevamiento de solo lectura. Cero cambios de código, cero cambios de
parámetros de negocio. No reemplaza ni modifica la entrega del 50% (CU-01/CU-02),
que ya está cerrada.

**Fuentes reutilizadas sin re-investigar** (ver ahí el detalle citado más abajo):
`docs/general/relevamiento_score_hibrido_cu04.md` (2026-08-09, verificado no
obsoleto: ningún archivo de scoring cambió después de esa fecha),
`docs/general/sesiones_19.md` (investigación previa del caso real),
`docs/general/checklist_cumplimiento_50.md` (límite de lo ya cerrado),
`docs/api/hallazgos_api_2.md` (respaldo empírico de constantes).

---

## 1. Resumen ejecutivo

El sistema funciona end-to-end tal como lo describe `CLAUDE.md`: agente captura →
API calcula score híbrido (IsoForest + LSTM) → decide nivel/acción → Redis persiste
→ agente enforcea → dashboard muestra. Esa parte está sólida y validada para la
entrega del 50%.

El problema puntual que disparó esta sesión (uid nuevo, evento a horario atípico →
`critico`/`terminar_y_denegar` en el primer evento) es **reproducible por diseño, no
un bug**, y tiene una causa raíz precisa: no existe baseline personal por usuario en
ningún punto del pipeline, y la regla de piso (`nivel_minimo="alto"`) se dispara con
una condición **OR** entre dos modelos independientes, sin ningún piso de volumen
mínimo ni período de gracia. Un usuario nunca visto puede recibir la acción de
enforcement más agresiva del catálogo desde el evento #1.

Comparado contra la propuesta original del PFI, el sistema implementado se apartó en
un punto central: la propuesta preveía un "Modelo Base Global" + "Fase de Inducción
de Perfil" (baseline personal, aprendizaje incremental) y "Ajuste de Umbrales" en vez
de bloqueo directo para usuario nuevo. Nada de eso existe hoy — se sustituyó por un
esquema más simple (features agregadas contra población de entrenamiento, regla de
piso fija). Es una simplificación razonable para el alcance de un PFI del 50%, pero
es una debilidad de diseño real de cara a CU-04 o a un uso productivo.

Además del caso de cold-start, se identificaron otros tres puntos de salto abrupto de
score/nivel no documentados hasta ahora: el cierre de día calendario (por diseño, pero
no señalado en `CLAUDE.md`), el cambio de cobertura "parcial"→"completa" al cerrarse
el primer bloque LSTM (salto discontinuo confirmado en código, no gradual), y el
recorte a `sin_score` por volumen. Se detalla cada uno con veredicto en la sección 3.

---

## 2. Funcionamiento general del sistema — pipeline end-to-end

```
Host → agent (poll+diff, 4 colectores) → POST /eventos → API (PDP)
  → IsoForest (agregado diario) + LSTM (buffer de 50 eventos)
  → combinación ponderada (w_iso) + decay exponencial + regla de piso
  → nivel_sugerido + accion_id
  → Redis (estado vivo) [+ Postgres si cierra el día]
  → respuesta al agente → enforcement local
  → dashboard (poll 7s)
```

**Captura (agent/collectors.py):** 4 colectores por polling/snapshot-diff —
`FileSystemCollector`, `ProcessCollector`, `AppAccessCollector` (allowlist de
exfil-tools), `NetworkCollector` (conexiones salientes ESTABLISHED). Cada señal de SO
se traduce al vocabulario congelado de CLUE-LDS (`file_created/written/renamed/
deleted`, `app_enabled/disabled`, `public_share_accessed`, `login_successful/
logout_occured`) porque el LSTM fue entrenado contra ese vocabulario de 44 tipos, sin
categorías nativas de "proceso" o "red". `Debouncer` (`agent/collectors.py:74-102`)
colapsa señales repetidas y limita eventos/minuto. `EventFactory.build()`
(`agent/collectors.py:391-402`) arma el payload congelado de `POST /eventos`; el
motor de scoring solo lee `uid, uidType, time, type, location.countryCode`
(docstring `agent/collectors.py:378-379`) — `id`, `params`, `role`, `isLocalIP` se
llenan por contrato de schema pero no se usan para calcular score.

**Scoring (api/app/scoring/):**
- IsoForest: 8 features diarias agregadas incrementalmente por evento
  (`features.py:25-28`, `DailyAggregateAccumulator.add_event`,
  `features.py:116-131,144-156`), escaladas y comparadas contra el `IsolationForest`
  ya entrenado sobre población (`isoforest_service.py:76-89`).
- LSTM: 8 features por evento (`features.py:19-22`), acumuladas en buffers no
  solapados de 50 (`lstm_service.py:19,36,42-48`); el error de reconstrucción por
  chunk se agrega en una media corriente por usuario, y esa media se convierte en
  percentil contra la distribución poblacional de medias-por-usuario de
  entrenamiento (`lstm_service.py:69-79`).
- Combinación: `combine_weighted_average(risk_iso, risk_lstm, w_iso=0.5)`
  (`scripts/_score_common.py:41-42`, invocado desde `hybrid_service.py:139-147`)
  cuando la cobertura es "completa"; 100% IsoForest cuando es "parcial".
- Regla de piso: `assign_nivel_con_piso` (`scripts/_score_common.py:85-101`) fuerza
  `nivel_minimo="alto"` si `is_anomaly_iso OR is_anomaly_lstm_user`
  (`config_score_hibrido.json:23-26`, invocada desde `hybrid_service.py:157-160`).
- Decay: `apply_temporal_decay` (`_score_common.py:55-75`), `vida_media_dias=3.0`,
  aplicado al pliegue del día calendario cerrado (`hybrid_service.py:109-121`).
- XAI: `explicar_features` (`explainability.py:35-52`) da z-score contra la
  distribución de entrenamiento de las 8 features IsoForest (`|z|>=1.0`, top 3),
  devuelto en el campo `"explicacion"` de la respuesta (`hybrid_service.py:178`) y
  recalculable bajo demanda vía `GET /usuarios/{uid}/score`
  (`routes.py:90-93`).

**Persistencia y consulta:** estado vivo en Redis (`redis_state.py`, `IsoDayState`,
`LstmState`, `HybridAnchorState`); Postgres solo recibe el agregado del día al
cerrarse (`historial_scores`). Endpoints relevantes: `POST /eventos` (entrada PDP),
`GET /usuarios/{uid}/score`, `GET /usuarios/{uid}/historial`, `GET /usuarios`
(listado dashboard), `POST /usuarios/{uid}/confirmar-accion` (RF-11, el agente
reporta ejecución real), `PUT /config/umbrales`, `PUT /config/acciones` (todos en
`routes.py`).

**Enforcement (agent/enforcement.py):** la API solo nombra la *clase* de acción
(`accion_id`); el agente elige el target concreto (proceso/carpeta) desde su propio
allowlist local (`agent/enforcement.py:19-31`) — separación deliberada porque el
canal HTTP no está firmado/autenticado end-to-end, y así se evita que un impersonador
de la API logre ejecución arbitraria en el endpoint. Enforcement real por defecto
(`--dry-run-enforcement` default `False`), acotado a `DEMO_ROOT`.

**Frontend:** dashboard de solo lectura (poll 7s vía `POLL_INTERVAL_MS`,
`frontend/src/lib/queryConfig.ts:1`) + editor de config (`umbrales`, `acciones`,
`reentrenamiento`, `notificaciones`). Confirmado sin lógica de negocio — el único
código cliente no trivial es `frontend/src/lib/riskDiff.ts`, un diff puro entre dos
snapshots ya calculados por la API (para decidir toasts), no recalcula score.

---

## 3. Saltos abruptos de score/nivel — inventario completo con veredicto

### a) Regla de piso (OR, sin corroboración, sin warm-up)

**Verificado con evidencia de código.** `assign_nivel_con_piso`
(`scripts/_score_common.py:85-101`) usa `is_anomaly_iso OR is_anomaly_lstm_user`, no
AND. `nivel_minimo="alto"` es constante fija (`config_score_hibrido.json:23-26`), sin
endpoint `PUT` — `config_store.py:3-6` lo dice explícitamente ("w_iso,
vida_media_dias y la regla de piso quedan fijos, no fueron pedidos como
configurables"). No hay ningún mínimo de eventos/muestras exigido antes de que
`is_anomaly_iso` pueda ser `True` (`isoforest_service.py:76-89` no valida tamaño de
muestra) — alcanzable desde el evento #1 de un uid nunca visto.

**Ejemplo numérico concreto** (caso real reproducido en `sesiones_19.md:40-72`):
evento #1 de uid limpio (confirmado por `404` previo), `login_successful` a las
21:50. `avg_hour` con z=3.51 y `off_hours_ratio` con z=2.13 contra la distribución de
entrenamiento → IsoForest marca `is_anomaly=True` con un solo dato agregado del día.
Resultado: `risk_score_hibrido=93.645`, `nivel_sugerido="critico"`,
`accion_id="terminar_y_denegar"`. Sin la regla de piso, y sin más contexto, ese mismo
evento aislado no tendría por qué justificar la acción de enforcement más agresiva
del catálogo — la regla de piso es exactamente la que fuerza el salto.

**Veredicto: cuestionable.** El mecanismo de la regla de piso en sí (diluir señales
extremas de un solo modelo mediante promedio ponderado) tiene respaldo estadístico
razonable (`docs/api/hallazgos_api_2.md` §3, Cell 29 de `Fase6_score_hibrido.ipynb`).
Pero el nivel elegido para el piso (`"alto"`, que en el mapeo por defecto dispara
`terminar_y_denegar`) **no tiene respaldo empírico** — no se comparó contra
`"medio"`/`"critico"` (`hallazgos_api_2.md` §3, confirmado). Combinado con la
condición OR y la ausencia de warm-up, es el punto de mayor impacto de todo el
inventario.

### b) Cierre de día calendario / pliegue del decay

**Verificado con evidencia de código.** `delta_days` en `apply_temporal_decay`
(`_score_common.py:72`) es siempre un número entero de días — el decay es
intrínsecamente una función escalón por día calendario, no un proceso continuo
intradía. El pliegue del día anterior ocurre una sola vez, en el primer evento del
día nuevo (`hybrid_service.py:109-121`); dentro del mismo día, el score se mueve
suavemente evento a evento porque solo cambia el agregado parcial de hoy
(`hybrid_service.py:151-154`, cálculo "provisional" no persistido como ancla nueva).

**Veredicto: justificado por diseño, no señalado en documentación.** El
comportamiento es intencional y está descrito en el docstring de
`hybrid_service.py:1-11`. No es un bug, pero es un salto real que ocurre una vez por
día por usuario activo — no está mencionado en `CLAUDE.md` como comportamiento
esperado, a diferencia de la regla de piso que sí tiene su fórmula documentada ahí.

### c) Transición de cobertura "parcial" → "completa" (evento que cierra el buffer LSTM de 50)

**Verificado con evidencia de código — salto discontinuo confirmado, no gradual.**
`determine_coverage` (`coverage.py:26-33`) pasa a `"completa"` apenas se completa 1
chunk LSTM. Dentro de `_mutate`, `update_lstm_buffer` (que puede cerrar el buffer)
corre en `hybrid_service.py:130`, **antes** de que `determine_coverage` se evalúe en
la línea `137` — o sea, en el mismo evento que cierra el buffer, la cobertura ya es
"completa" para ese evento. El blend cambia de 100% IsoForest (`hybrid_service.py:146`)
a 50/50 IsoForest/LSTM (`hybrid_service.py:139-147`, `w_iso=0.5`) en un solo paso.

Nota: "evento #50" no es un conteo absoluto fijo — eventos con `type_encoded=None`
(tipo no reconocido en entrenamiento) no avanzan el buffer (`lstm_service.py:33-34`),
así que el evento exacto donde ocurre el salto depende de los datos.

**Ejemplo numérico ilustrativo** (cálculo directo con la fórmula ya confirmada, sin
tocar el sistema en vivo): supongamos `risk_score_iso=93.6` constante (como en el
caso real) y que al cerrarse el chunk 50 el LSTM da `lstm_risk_user=20` (usuario con
comportamiento temporal normal salvo el horario). Antes del cierre: score = 93.6
(100% IsoForest). En el evento que cierra el chunk: score = `0.5*93.6 + 0.5*20 =
56.8` — un salto de -36.8 puntos en un solo evento, potencialmente de "critico" a
"medio". Si en cambio `lstm_risk_user=90` (patrón temporal también anómalo), el
salto es de 93.6 a `0.5*93.6+0.5*90=91.8`, casi imperceptible. La magnitud del salto
depende enteramente de cuánto difieran los dos scores en el momento del cierre — y
puede ser grande en cualquier dirección.

**Veredicto: cuestionable.** No hay nada técnicamente incorrecto en el cálculo, pero
el salto no está suavizado (por ejemplo con una transición gradual de peso a medida
que se acumulan eventos hacia el primer chunk) y no está documentado como
comportamiento esperado en ningún lado del repo, a diferencia de la regla de piso o
el decay diario.

### d) Corte de volumen a `sin_score`

**Verificado con evidencia de código.** `SERVICE_ACCOUNT_VOLUME_THRESHOLD=500_000`
(`hybrid_service.py:29`, mirrored en `coverage.py:19`) o `uid_type="ipaddress"` hacen
que `_mutate` devuelva `_sin_score_response` (`hybrid_service.py:76-83,104-107`) —
`risk_score_hibrido`/`nivel_sugerido` pasan de valores numéricos a `None` en un solo
evento, sin transición.

**Veredicto: justificado por diseño.** Es un mecanismo de exclusión explícito para
cuentas de servicio/IPs, con un motivo razonable (esos perfiles no calzan con el
modelo entrenado sobre comportamiento humano). No es cuestionable como mecanismo,
aunque tampoco está mencionado en `CLAUDE.md`.

### e) Cambios de configuración en caliente

**Verificado con evidencia de código.** `get_umbrales`/`get_acciones`
(`config_store.py:46-49,91-93`) leen Redis en vivo en cada llamada. Un `PUT
/config/umbrales` o `PUT /config/acciones` entre dos eventos consecutivos del mismo
uid puede cambiar `nivel_sugerido`/`accion_id` sin que cambie
`risk_score_hibrido`.

**Veredicto: justificado por diseño** — es exactamente el propósito de que esos
parámetros sean runtime-editables (ajuste operativo sin reiniciar). No es un salto
del *score*, sino de su interpretación; se incluye en el inventario por completitud
porque el usuario final ve el mismo efecto (cambio de nivel/acción).

---

## 4. Viabilidad para uso real

### Fortalezas (verificado)

- Separación PEP/PDP limpia y consistente en todo el código (agente nunca decide,
  API nunca ejecuta en el host).
- Contrato de evento congelado y explícito, con documentación de qué campos importan
  realmente al scoring (`agent/collectors.py:378-379`).
- Decay temporal con respaldo estadístico parcial (`vida_media_dias=3.0` parte de un
  estadístico real, mediana de gap poblacional) y mecánica correctamente implementada.
- XAI funcional para IsoForest (z-score, top-3 features, umbral de significancia) —
  cumple el objetivo de explicabilidad del PFI, aunque de forma incompleta (ver
  debilidades).
- Umbrales y mapeo nivel→acción runtime-editables sin tocar código, con auditoría de
  cambios (RF-17, `POST/GET /config/auditoria`).
- Enforcement con separación de autoridad (API nombra clase, agente elige target) —
  mitiga el riesgo de que un canal no autenticado se convierta en ejecución arbitraria.

### Debilidades (verificado con evidencia de código) y gravedad si se usara con usuarios reales mañana

- **Ausencia total de baseline personal por usuario — gravedad alta.** Ningún punto
  del pipeline compara a un usuario contra su propio histórico; todo es contra
  población de entrenamiento. Un usuario real con horario atípico legítimo (turno
  nocturno, huso horario distinto, trabajo remoto ocasional) recibiría el mismo trato
  que un ataque, indefinidamente — no solo en el arranque. Esto no es exclusivo del
  cold-start: incluso un usuario con meses de antigüedad sigue comparándose contra la
  población, no contra sí mismo.
- **Regla de piso sin warm-up ni corroboración — gravedad alta.** Ya detallado en 3.a.
  En producción, esto generaría una tasa alta de falsos positivos de máxima severidad
  para cualquier usuario cuyo patrón se aparte, aunque sea levemente y una sola vez,
  de la población de entrenamiento.
- **XAI incompleto — gravedad media.** `explicar_features` solo cubre las 8 features
  IsoForest (`explainability.py:35-52`); no hay explicación equivalente para las 8
  features LSTM ni para `lstm_risk_user`. Un analista SOC viendo un score alto
  impulsado principalmente por la señal LSTM no tiene forma de saber qué feature
  temporal lo disparó — reduce la utilidad práctica de la explicabilidad justo en los
  casos donde más se necesita (comportamiento en secuencia, no agregado).
- **Salto no suavizado en el cierre del primer chunk LSTM — gravedad media.**
  Detallado en 3.c. Puede producir tanto falsos positivos como falsos negativos
  bruscos, dependiendo de qué lado del blend domine.
- **Constantes de negocio sin calibración empírica completa — gravedad media,
  ya reconocida en `CLAUDE.md`.** `w_iso`, el nivel de la regla de piso, y los
  umbrales 40/70/90 son puntos de partida razonados pero no calibrados con
  ROC/ground-truth (`hallazgos_api_2.md` §3-4). Esto no es un hallazgo nuevo de esta
  sesión, pero es relevante para viabilidad productiva: el sistema no tiene evidencia
  cuantitativa de que sus umbrales minimicen falsos positivos/negativos.
- **Auth fail-open — gravedad alta para producción, fuera de alcance del 50% por
  diseño.** Ya documentado en `CLAUDE.md` como simplificación temporal, se repite
  aquí solo para el análisis de viabilidad conjunta: sin las API keys configuradas,
  cualquiera puede enviar eventos falsos o leer/cambiar configuración.

### Distinción alcance-50%-aceptado vs. debilidad de fondo

| Punto | Categoría |
|---|---|
| Ausencia de baseline personal | Debilidad de fondo — relevante para CU-04 |
| Regla de piso OR sin warm-up | Debilidad de fondo — relevante para CU-04 |
| XAI incompleto (falta LSTM) | Debilidad de fondo — mejora incremental posible |
| Salto en cierre de chunk LSTM | Debilidad de fondo — mejora incremental posible |
| Calibración empírica incompleta de constantes | Ya reconocido en `CLAUDE.md`, pendiente declarado, no una sorpresa |
| Auth fail-open | Alcance del 50%, aceptado a propósito — no tocar sin decisión explícita del autor |
| Sin TLS (RF-02) | Alcance del 50%, aceptado a propósito (checklist) |
| No se puede definir nueva regla más allá de 4 niveles (RF-13) | Alcance del 50%, aceptado a propósito (checklist) |

---

## 5. Comparación contra la propuesta original — punto por punto

### Extracto 1: manejo de Cold Start propuesto

> "Modelo Base Global... Fase de Inducción de Perfil... Aprendizaje Incremental...
> Ajuste de Umbrales... el sistema no lo bloquea de inmediato... eleva el score de
> riesgo para forzar una validación."

**Estado real, verificado con evidencia de código:** no implementado tal cual.
- "Modelo Base Global" (features típicas de infraestructura, ej. `lsass.exe`,
  horarios laborales comunes): existe algo parcialmente análogo — el modelo
  IsoForest/LSTM entrenado sobre población es, de hecho, un baseline global fijo. Pero
  no distingue "comportamiento común del departamento de IT" de "comportamiento
  anómalo real"; es un solo modelo poblacional sin segmentación por rol/área.
- "Fase de Inducción de Perfil" con aprendizaje incremental por usuario: **no
  existe.** No hay ningún estado en `redis_state.py` que acumule un baseline propio
  del uid a lo largo del tiempo para comparación (solo `IsoDayState`/`LstmState`, que
  son agregados corrientes comparados contra población, no contra sí mismos).
- "Ajuste de Umbrales" en vez de bloqueo directo: **no existe.** Lo que hoy ocurre
  ante un usuario nuevo con comportamiento atípico es exactamente el bloqueo directo
  que la propuesta buscaba evitar — regla de piso a `"alto"` → `terminar_y_denegar`
  (ver 3.a), sin paso intermedio de validación reforzada.

**Motivo del apartamiento, según lo documentado:** no hay una justificación técnica
explícita en `CLAUDE.md` ni en las bitácoras de por qué se abandonó el baseline
personal — es una simplificación de alcance implícita, consistente con el principio
general de "simplicidad sobre escalabilidad" de `CLAUDE.md`, pero no está señalada
como decisión consciente en el apartado de restricciones conocidas.

**Veredicto: apartamiento razonable como simplificación de alcance para un PFI del
50%, pero es la brecha más relevante para CU-04** — es literalmente el mecanismo que
la propuesta original diseñó para evitar el problema que hoy se está discutiendo.

### Extracto 2: decaimiento temporal propuesto

> "Si un usuario se portó mal hace tres días, no es justo que hoy lo bloqueemos por
> una acción menor; el factor de decaimiento ajusta esa sensibilidad."

**Estado real:** implementado y alineado con la propuesta. `apply_temporal_decay`
(`_score_common.py:55-75`) con `vida_media_dias=3.0` (coincide con el "tres días" del
ejemplo textual de la propuesta) reduce el peso de comportamiento pasado a medida que
pasa el tiempo sin nuevos eventos. Es el único de los 4 extractos completamente
implementado como se planteó.

**Veredicto:** sin apartamiento significativo.

### Extracto 3: rol de IsoForest / LSTM

> "Modelos no supervisados... Isolation Forest... LSTM... captura dependencias
> temporales."

**Estado real:** implementado tal como se planteó — dos modelos no supervisados,
IsoForest sobre agregados y LSTM sobre secuencia, combinados. Coincide con el marco
teórico.

**Veredicto:** sin apartamiento. La brecha no está en qué modelos se usan, sino en
contra qué se comparan (población vs. individuo, ver Extracto 1).

### Extracto 4: XAI / explicabilidad

> "El jurado querrá saber por qué el sistema dice que un usuario es peligroso...
> variaciones de la normalidad."

**Estado real:** parcialmente implementado. Existe explicación por z-score, pero
solo para las 8 features de IsoForest (`explainability.py:35-52`), no para las
features LSTM (ver 4, debilidades). El concepto general ("variaciones de la
normalidad" vía z-score) sí está presente y es coherente con la propuesta.

**Veredicto:** apartamiento parcial razonable para el alcance del 50%, pero limita el
objetivo de explicabilidad exactamente en el modelo (LSTM) que más importa para
patrones temporales como el del caso de cold-start.

---

## 6. Caso concreto: score crítico en el primer evento por horario atípico

**Explicación en términos simples:** el sistema aprendió, durante el entrenamiento,
"cómo se comporta la población en general" — a qué hora suele conectarse la gente, en
cuántos países, con cuántos eventos por día, etc. Cuando llega un usuario nuevo, el
sistema no tiene ningún registro propio de ese usuario todavía, así que lo único que
puede hacer es comparar su primer evento contra ese promedio poblacional. Un
"z-score" es, en términos simples, cuántas desviaciones estándar se aleja un valor del
promedio esperado — z=3.51 en `avg_hour` significa que la hora de ese evento (21:50)
es mucho más rara de lo habitual en la población de entrenamiento. El sistema no tiene
forma de distinguir "este usuario en particular siempre trabaja de noche" de "esto es
un ataque a las 21:50" — porque no hay ningún concepto de "esto es normal PARA ESTE
usuario todavía" en ningún punto del código (ver sección 5, Extracto 1). Y la regla de
piso agrava esto porque basta que **una sola** de las dos señales (IsoForest o LSTM)
marque algo raro, sin necesidad de que la otra lo confirme — no exige corroboración.

**Estado actual verificado (código de hoy, no solo la investigación de
`sesiones_19.md`):** se confirmó leyendo el código vigente (no solo citando la
sesión anterior) que ningún archivo relevante a este mecanismo cambió después del
2026-08-09 (`hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`,
`features.py`, `coverage.py`, `_score_common.py`, `config_score_hibrido.json`, todos
con último commit el 2026-08-04 o antes según `git log`, salvo un cambio en
`redis_state.py` del 2026-08-09 que solo toca el límite de eventos recientes
persistidos, no el cálculo del score). Rastreando la cadena en el código actual:
`score_isoforest` (`isoforest_service.py:76-89`) no exige mínimo de muestras →
`is_anomaly_iso` puede ser `True` con `n_events=1` → `assign_nivel_con_piso`
(`_score_common.py:85-101`) fuerza `nivel_minimo="alto"` → el mapeo nivel→acción por
defecto asigna `terminar_y_denegar` a `"critico"` (el score combinado ya daba 93.6,
por encima del umbral 90). **Conclusión: hoy, con el código actual, el mismo
escenario (uid nuevo, evento a las 21:50) daría el mismo resultado.** No hubo ningún
cambio de código posterior que lo mitigue.

---

## 7. Factores que hoy entran en el cálculo del score

### Features IsoForest (agregado diario, comparadas contra población de entrenamiento)

| Feature | Qué mide | Fuente |
|---|---|---|
| `n_events` | cantidad de eventos del uid en el día | `features.py:25-28` |
| `n_distinct_types` | cuántos tipos de evento distintos ocurrieron | ídem |
| `n_distinct_countries` | cuántos países distintos en las conexiones/ubicación | ídem |
| `n_file_events` | cantidad de eventos de archivo | ídem |
| `n_login_events` | cantidad de eventos de login/logout | ídem |
| `avg_hour` | hora promedio de actividad del día | ídem |
| `off_hours_ratio` | proporción de eventos fuera de horario laboral | ídem |
| `type_entropy` | qué tan diversa/pareja es la mezcla de tipos de evento | ídem |

### Features LSTM (por evento, agrupadas en buffers no solapados de 50, comparadas contra población de entrenamiento)

| Feature | Qué mide | Fuente |
|---|---|---|
| `type_encoded` | tipo de evento codificado | `features.py:19-22` |
| `hour_sin`/`hour_cos` | hora del día codificada cíclicamente | ídem |
| `dow_sin`/`dow_cos` | día de la semana codificado cíclicamente | ídem |
| `time_delta_sec` | segundos desde el evento anterior | ídem |
| `country_changed` | si cambió el país respecto al evento anterior | ídem |
| `type_changed` | si cambió el tipo de evento respecto al anterior | ídem |

### Combinación y decisión

| Elemento | Qué hace | Constante fija (no runtime) / Runtime-editable |
|---|---|---|
| `w_iso` | peso de IsoForest en el blend (0.5 hoy) | **Fija** — `config_score_hibrido.json`, sin endpoint PUT |
| `vida_media_dias` | half-life del decay (3.0 días) | **Fija** — ídem |
| `nivel_minimo` (regla de piso) | nivel mínimo forzado si algún modelo marca anomalía | **Fija** — ídem, `config_store.py:3-6` lo confirma explícito |
| Umbrales por nivel (40/70/90) | rangos de score → bajo/medio/alto/critico | **Runtime-editable** vía `PUT /config/umbrales` |
| Mapeo nivel→`accion_id` | qué acción de enforcement corresponde a cada nivel | **Runtime-editable** vía `PUT /config/acciones` |

---

## 8. Factores alternativos a considerar para CU-04 (propuesta para discusión, no implementada)

Cada opción requeriría, para poder aplicarse, evidencia empírica documentada según la
regla ya vigente en `CLAUDE.md` — nada de esto se implementó ni se calibró en esta
sesión.

| Opción | Qué resolvería | Complejidad que agrega | Evidencia necesaria | Trade-off |
|---|---|---|---|---|
| **Baseline personal por usuario** (comparar contra histórico propio, no solo población) | Distingue "usuario nuevo con horario raro" de "usuario que siempre tuvo ese horario" — es el ítem de mayor impacto potencial y el más alineado con la propuesta original ("Fase de Inducción de Perfil") | Alta: requiere nuevo estado persistente por usuario, decidir ventana de aprendizaje, posible reentrenamiento incremental | Comparación offline (histórico vs. población) mostrando reducción de falsos positivos sin aumentar falsos negativos | Un baseline que se adapta al usuario es también una superficie que un atacante paciente puede "entrenar" para que su comportamiento futuro parezca normal — necesita límites de cuánto puede desviarse el baseline por sesión |
| **Warm-up configurable** (mínimo de eventos/días de antigüedad antes de que la regla de piso pueda aplicar) | Evita que un solo evento aislado de un uid nuevo dispare el nivel máximo | Baja-media: un contador y una condición adicional en `assign_nivel_con_piso` | Definir el umbral de "mínimo" con datos reales (¿cuántos eventos hacen falta para que el z-score sea confiable?) | Durante la ventana de gracia, comportamiento genuinamente malicioso de un uid nuevo tendría respuesta más débil — ventana explotable si el warm-up es muy largo |
| **AND en vez de OR en la regla de piso** (o piso distinto según 1 vs. 2 señales coincidentes) | Exige corroboración entre IsoForest y LSTM antes de forzar el piso, reduce falsos positivos de un solo modelo | Baja: cambio de condición lógica, ya aislado en `assign_nivel_con_piso` | Comparar tasa de falsos positivos/negativos con AND vs. OR sobre datos históricos | Reduce sensibilidad: un atacante que evada un solo modelo (ej. solo el temporal, no el agregado) no dispararía el piso — habría que revisar si eso reintroduce el problema que el piso buscaba evitar |
| **`nivel_minimo` runtime-editable** | Permite ajustar operativamente el nivel del piso sin tocar código, igual que ya pasa con umbrales/acciones | Baja: mismo patrón que `config_store.py` ya usa para umbrales/acciones | Ninguna evidencia nueva estrictamente necesaria para *exponer* el parámetro — pero cambiar su *valor* sí requeriría evidencia, igual que cualquier otro parámetro de negocio | Da más poder operativo pero también más superficie de mal uso/errores de configuración en producción |
| **Modo "usuario nuevo"** (acción más suave, ej. `alertar`/`notificar_admin`, durante las primeras N horas/eventos de un uid nunca visto) | Implementa directamente el "Ajuste de Umbrales" que planteaba la propuesta original — valida sin bloquear de entrada | Media: requiere lógica de estado ("¿es la primera vez que veo este uid?") y probablemente interactúa con el warm-up de arriba | Definir N con criterio (no solo intuición) y validar que sigue detectando ataques reales en esa ventana | Ventana de gracia explícita — mismo riesgo de "operar por debajo del radar" que las opciones anteriores, pero más visible/auditable porque es una regla de negocio explícita en vez de un efecto colateral del umbral |
| **Señal de contexto tipo "Corporate Baseline"** (¿el proceso/archivo tocado es común en el departamento, o es algo crítico?) | Acerca el sistema al "Modelo Base Global" de la propuesta original — permitiría bajar la severidad si la acción en sí es de bajo riesgo aunque el horario sea raro | Alta: requiere una taxonomía de criticidad de recursos que hoy no existe en ningún lado del código (confirmado: no se encontró nada parecido en `features.py`, `collectors.py` ni en los modelos entrenados) | Habría que definir y validar esa taxonomía contra datos reales antes de usarla como señal | Mantener esa taxonomía actualizada es trabajo operativo continuo; si queda desactualizada, puede subestimar riesgo real |

**Confirmado por código:** no existe hoy ningún concepto de "Corporate Baseline"
segmentado por rol/departamento ni taxonomía de criticidad de recursos — el único
"baseline" es el modelo poblacional único entrenado sobre todo el dataset.

---

## 9. Pendientes / preguntas abiertas que quedaron sin poder verificar en esta sesión

- No se corrió ninguna verificación empírica en vivo (Redis/Postgres reales) del
  salto de la sección 3.c — el ejemplo numérico es un cálculo directo con la fórmula
  ya confirmada en código, no una corrida real. Si se quiere el dato exacto con datos
  reales de un usuario, haría falta un uid descartable con `--dry-run-enforcement` y
  limpieza posterior vía `DELETE /usuarios/{uid}` (no se hizo por no ser
  estrictamente necesario para responder la pregunta planteada).
- `sesiones_19.md` había señalado como pendiente agregar el comportamiento de
  cold-start a la sección "Restricciones y limitaciones conocidas" de `CLAUDE.md` —
  a la fecha de esta sesión (2026-08-10) sigue sin hacerse. No se aplicó en esta
  sesión por estar fuera de alcance (solo lectura), pero queda como acción
  pendiente concreta si el autor decide tomarla.
- El documento de propuesta original completo (con los 4 extractos citados) no está
  en el repo — la comparación de la sección 5 se hizo contra el texto que pegó el
  autor en el pedido, no contra un archivo versionado. Si existe el documento
  original en otro lado, valdría la pena incorporarlo a `docs/` para futuras
  referencias.
- No se estimó cuantitativamente el impacto de ninguna de las opciones de la sección
  8 (tasa de falsos positivos/negativos) — son propuestas para discusión, no
  evaluadas con datos todavía.

---

## 10. Hallazgos de auditoría de código pre-50% (2026-08-13)

Sección agregada por una auditoría de solo lectura separada, con alcance
`agent/` + `api/app/scoring/` (detalle completo, incluyendo los hallazgos de
Categoría A ya resueltos con diff propuesto sin aplicar, en
`docs/general/auditoria_codigo_pre50.md`). Lo que sigue es exclusivamente
Categoría B de esa auditoría: cosas que tocan lógica de negocio, scoring,
enforcement, o archivos ya marcados como validados — **no se tocan bajo
ninguna circunstancia antes del 18/08**, van al backlog sin prioridad
asignada. **No mezclada con el trabajo de CU-04 ya priorizado en las
secciones 1-9 de arriba** — esta sección es independiente de esa
priorización, queda aparte a propósito para que el autor decida la prioridad
relativa después del 18/08.

| Hallazgo | Archivo(s) | Por qué importa | Esfuerzo estimado |
|---|---|---|---|
| Filtro de marcador de proceso triplicado | `agent/collectors.py` (`NetworkCollector._matched_pids`), `agent/enforcement.py` (`_terminate_marked_processes`, `_suspend_marked_processes`) | Mismo patrón "proceso propio + mismo usuario + marcador en cmdline" copiado 3 veces en 2 archivos que no se importan entre sí — un cambio de criterio de matching aplicado en un solo lugar deja los otros dos desincronizados sin error visible. | Baja |
| `NETWORK_SCOPE_MARKED`/`NETWORK_SCOPE_ALL` duplicadas | `agent/collectors.py:230-231`, `agent/config.py:63-64` | Mismos valores hoy, pero sin import compartido — divergencia silenciosa posible (comparación de strings, sin error de import). | Baja |
| Bug `--revert` exit code 0 con fallo interno de `icacls` | `agent/enforcement.py:165-186`, `agent/main.py:243-253` | Ya confirmado y citado en `checklist_cumplimiento_50.md` como motivo de que RNF-06 bajó de Implementado a Parcial. Cualquier script/tarea programada que confíe en el exit code de `python -m agent.main --revert` no se entera de un fallo real de reversión. | Media (el fix en sí es acotado — propagar el resultado de `_run_icacls` hasta el exit code — pero toca el camino de enforcement, así que exige revalidar contra `run_regression_test.py` y `ensayo_demo_pep.py` igual) |
| Colectores con protección de errores inconsistente | `agent/collectors.py` (`ProcessCollector.poll`, `AppAccessCollector.poll` vs. `NetworkCollector.poll`) | Tres colectores estructuralmente equivalentes, solo uno envuelve su snapshot en try/except a nivel de `poll()`. Sin comentario que justifique la asimetría. | Baja |
| `enforcer.apply()` sin try/except en el loop principal | `agent/main.py:181` (dentro de `handle_signal`), `run()` | Fallas de red degradan con gracia (logueadas, el loop sigue); una excepción no anticipada en enforcement tumba el proceso completo del agente sin log de "agente caído". Asimetría de robustez entre dos caminos igual de críticos. | Media |
| `_deny_vigente` con side-effect oculto | `agent/enforcement.py:187-207` | El nombre sugiere consulta pura, pero muta `self._path_denied`. Riesgo de confusión para quien mantenga este código después. | Baja |
| `watch_dirs` sin el guardrail de `DEMO_ROOT` | `agent/config.py` (`AgentConfig.validate`) | `protected_path` sí se valida contra `DEMO_ROOT`; `watch_dirs` no — con `AGENT_AUTO_CREATE_DEMO_DIR=1` el agente puede crear carpetas fuera de `DEMO_ROOT` vía `--watch-dir`. Toca el guardrail de seguridad central del proyecto (CLAUDE.md: "el agente actúa solo dentro de `DEMO_ROOT`"). | Media |
| `POST /eventos` sin try/except propio | `api/app/scoring/routes.py:79-83` | El endpoint más crítico del PDP no tiene manejo de errores propio — una excepción no anticipada en `process_event` cae como 500 crudo, sin traducción, a diferencia de los endpoints `PUT /config/*` que sí capturan `ValueError`. | Media |
| `DELETE /usuarios/{uid}` no captura el re-lanzamiento de `delete_historial` | `api/app/scoring/routes.py:139-158`, `history_store.py:97-101` | `history_store.delete_historial` está documentado explícitamente para re-lanzar ("el endpoint de borrado necesita saber si realmente funcionó"), pero `routes.py` no lo captura — el "necesita saber" nunca se traduce en una respuesta HTTP controlada, cae en 500 sin manejar igual que si no se hubiera documentado nada. | Baja |
| Asimetría `get_historial` vs. resto de `history_store.py` | `api/app/scoring/history_store.py` (`get_historial` traga excepciones y devuelve `[]`; `list_historial_uids`/`delete_historial` re-lanzan) | `GET /usuarios/{uid}/historial` nunca puede distinguir "sin historial" de "Postgres caído" — y `HistorialScoresOut` no tiene campo `postgres_ok`, a diferencia de `UsuariosHistorialOut`/`AuditoriaListOut` que sí lo tienen. | Media |
| `accion_id="notificar_admin"` ya no dispara nada por sí solo | `api/app/scoring/config_store.py` (catálogo `ACCIONES_VALIDAS`), `hybrid_service.py` (gate real vía `notif_niveles`) | Un admin puede configurar `nivel→accion_id="notificar_admin"` esperando que dispare un mail (por el nombre) y no pasa nada si `notif_niveles[nivel]` está en `False` — el propio catálogo de acciones queda con un valor cuyo nombre ya no describe su efecto real. | Baja (es un problema de UX/naming del catálogo, no de lógica rota) |
| `SERVICE_ACCOUNT_VOLUME_THRESHOLD` duplicado | `api/app/scoring/hybrid_service.py:29`, `coverage.py:19` | Mismo valor (`500_000`) en dos constantes independientes que alimentan la reclasificación a `sin_score` por volumen — afecta `cobertura`, que a su vez afecta cuánta confianza se deposita en el score. Cambiar una sin la otra es un divergencia de negocio silenciosa, no solo estética. | Baja |
| Lista de 4 niveles hardcodeada en `schemas.py` | `api/app/scoring/schemas.py` (`UmbralesConfig.as_dict`, `AccionesConfig.as_dict`, default de `NotificacionesConfig.notif_niveles`) vs. `config_store.NIVEL_ORDEN` | Mismo riesgo de divergencia silenciosa que el punto anterior. No se propuso como diff en la auditoría porque no se confirmó ausencia de ciclo de import entre `schemas.py` y `config_store.py` — requiere investigar el grafo de imports antes de decidir el enfoque. | Baja–Media (depende de si hay ciclo) |
| TensorFlow y 8 dependencias más sin pin de versión | `api/requirements.txt` | `ml_core/requirements.txt` fija todo; `api/requirements.txt` mezcla pines estrictos con dependencias sueltas (`tensorflow`, `pandas`, `numpy`, `scipy`, `sqlalchemy`, `cryptography`, `python-jose`, `joblib`, `requests`). Riesgo de que una actualización de TensorFlow rompa la carga de `lstm_autoencoder.keras` sin aviso. | Media (fijar versiones requiere probar que el artefacto entrenado sigue cargando con la versión fijada) |
| Lógica de "modo usuario nuevo" sin reflejo en documentos formales de requerimientos | `api/app/scoring/hybrid_service.py` (commit `f2abe5a`, rama `coldstart-mejoras-pre18`) | Fuerza `accion_id="alertar"` para uids con `total_events < 20` fuera de `EVENTOS_RECURSO_SENSIBLE`. Está bien documentada y validada en `docs/general/accion1_modo_usuario_nuevo.md` y `accion1_excepcion_recurso_y_ruido_fondo.md` (con regression test antes/después, sin nuevos MISMATCH), pero no aparece en `requerimientos_funcionales_50porciento.md` ni en `checklist_cumplimiento_50.md` ni en `estado_casos_de_uso.md`. Tiene solapamiento conceptual con RF-24/25 de CU-04 (período de aprendizaje) implementado dentro de CU-01, sin que el autor haya decidido formalmente si es un adelanto de CU-04 o un parche puntual de CU-01. **Decisión pendiente del autor**: ¿reflejar esto en los documentos de requerimientos como parte de CU-01, o tratarlo como una implementación parcial y no oficial de CU-04 a reconciliar cuando se aborde ese caso de uso? Ver detalle cruzado en `docs/general/verificacion_requerimientos_50.md`. | — (no es esfuerzo de código, es una decisión de alcance/documentación) |

**Nota sobre prioridad**: ninguno de estos hallazgos tiene prioridad
asignada acá a propósito — eso lo decide el autor después del 18/08, en una
sesión aparte, junto con la priorización ya existente de CU-04 en las
secciones 1-9 de este mismo documento.
