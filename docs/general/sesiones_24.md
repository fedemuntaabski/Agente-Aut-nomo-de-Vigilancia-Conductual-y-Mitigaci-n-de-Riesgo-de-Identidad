# Sesión 24 — Inventario de cobertura: guion de demo actual vs catálogo RF/HU/CU

Fecha: 2026-08-16. Research read-only, sin cambios de código ni de configuración.

## Pedido

Cruzar las 4 escenas del guion de demo actual contra el catálogo de RF/HU/CU y
responder tres preguntas puntuales sobre gaps de cobertura orgánica, con evaluación
de viabilidad de cierre por ítem (demostrable controlado y reproducible, vs.
impredecible estilo el caso ya descartado de `outlook.exe`, ver
[[outlook-marker-inestable-vs-notepad]]).

## Escenas consideradas

| # | Script | Mecanismo | Nivel/acción que alcanza hoy de forma orgánica |
|---|---|---|---|
| 1 | `scripts/caso_bajo_riesgo.py` | In-process (`TestClient`, `SCORING_FAKE_REDIS=1`), payloads armados a mano | Se mantiene en bajo/medio (el script aborta si ve alto/critico) → `accion_id="alertar"` |
| 2 | `scripts/demo_exfil.py` | Agente real + API real, actividad de filesystem real sobre `DEMO_ROOT/confidencial` + override de país/isLocalIP para simular VPN | Alto en ciclo 5 (hora 11 ART), crítico (~98) con país simulado — **con el mapeo default de código** |
| 3 | `scripts/caso_app_no_monitoreada.py` | Agente real (`AppAccessCollector`, marcador `notepad.exe`) + API real, apertura/cierre manual del marcador | Medio (objetivo default); no llega a alto salvo combinarlo con el override de VPN de la escena 2 |
| 4 | `scripts/catalogo_acciones.py` | In-process, mismo guion calibrado que `ensayo_demo_pep.py`, con `PUT /config/acciones` antes de cada pasada | Recorre bajo/medio/alto/critico de forma orgánica, pero el `accion_id` final es forzado por el PUT, no por el mapeo vigente |

Fuente del catálogo RF/HU/CU: `docs/general/requerimientos_funcionales_50porciento.md`
(catálogo completo) + `docs/general/estado_casos_de_uso.md` (estado real vs código,
confirma explícitamente que CU-01 y CU-02 son los que están en foco del 50%; CU-03
—reentrenamiento— y CU-04 —cold-start— quedan fuera de foco, CU-04 sin código).

---

## 1) De las 6 acciones, ¿cuáles se disparan de forma orgánica?

Mapeo default de código (`api/app/scoring/config_store.py:83-88`,
`ACCIONES_DEFAULT`):

```
bajo    → alertar
medio   → alertar
alto    → terminar_procesos
critico → terminar_y_denegar
```

`denegar_carpeta`, `suspender_proceso` y `notificar_admin` **no aparecen en ningún
punto del mapeo default** — no existe combinación de nivel alcanzable orgánicamente
que los dispare. Las únicas apariciones de esas tres acciones en todo el guion de
demo son las dos pasadas forzadas de `catalogo_acciones.py` vía `PUT
/config/acciones`.

| Acción | ¿Orgánica en alguna escena? | Dónde |
|---|---|---|
| `alertar` | Sí | Escena 1 (bajo/medio), escena 3 (medio) |
| `terminar_procesos` | Sí, en principio | Escena 2, nivel alto — **ver caveat abajo** |
| `terminar_y_denegar` | Sí, en principio | Escena 2, nivel crítico (con VPN) — **mismo caveat** |
| `denegar_carpeta` | **Nunca** | Solo forzada en escena 4 (pasada 1, crítico) |
| `suspender_proceso` | **Nunca** | Solo forzada en escena 4 (pasada 1, medio) |
| `notificar_admin` | **Nunca** | Solo forzada en escena 4 (pasada 2, medio) |

**Caveat que cambia el diagnóstico**: `PUT /config/acciones` persiste en Redis, y
hay evidencia (memoria [[accion-alto-override-activo]], confirmada en
`sesiones_23.md:100-102`) de que el Redis real tiene un override **`alto →
alertar`** activo desde antes del 2026-08-11, sin reconfirmación reciente sobre qué
queda para `critico`. Si ese override sigue activo al momento de grabar, la escena 2
no mostraría `terminar_procesos` en el nivel alto — mostraría `alertar`, igual que
la escena 1 y 3. Es decir: **hoy, sin verificar `GET /config/acciones` antes de
grabar, solo `alertar` está garantizado como orgánico**; `terminar_procesos` y
`terminar_y_denegar` dependen de que el mapeo esté en su default de fábrica en ese
momento.

**Viabilidad de cierre**: el caveat de `terminar_procesos`/`terminar_y_denegar` es
controlado y reproducible — se resuelve con un `GET /config/acciones` (y, si hace
falta, un `PUT` de vuelta al default) antes de grabar, mismo procedimiento ya
aplicado en sesiones 22/23. No requiere código. El gap real de
`denegar_carpeta`/`suspender_proceso`/`notificar_admin` requiere una decisión de
guion: o se acepta que solo se muestran forzadas (escena 4, ya lo hace y lo declara
explícitamente como catálogo, no caso orgánico), o se diseña una escena nueva que
alcance naturalmente el nivel que las dispare — pero como ninguna combinación de
nivel del mapeo default las alcanza, **no hay forma de mostrarlas orgánicamente sin
tocar antes la config** (no es un problema de reproducibilidad de evento, es
estructural al mapeo vigente).

---

## 2) Colectores en juego — comportamiento sin ejercitar

`FileSystemCollector` y `AppAccessCollector` están cubiertos (escenas 1/2 y 3
respectivamente). Verificado directo en código:

**`NetworkCollector` no dispara orgánicamente en ninguna escena actual.**
`agent/main.py:191-196` confirma que siempre se instancia
(`NetworkCollector(cfg.process_markers, scope=cfg.network_scope)`, default
`scope="marked"`, mirando conexiones de `process_markers=("demo_exfil",)` —
`agent/config.py:27,65`). Pero `scripts/demo_exfil.py::ciclo_exfiltracion` solo hace
I/O de archivo local (crear/reescribir/renombrar/borrar) y lanza un subproceso
auxiliar que únicamente duerme (`_lanzar_auxiliar`, `time.sleep`) — ningún paso abre
una conexión de red saliente real. El "VPN" de la escena es enteramente metadata:
escribe `COUNTRY_OVERRIDE_FILE`/`ISLOCALIP_OVERRIDE_FILE`
(`agent/config.py:42-47`), que `country_provider`/`is_local_ip_provider`
(`agent/collectors.py:453-546`) usan para anotar `location.countryCode`/`isLocalIP`
en los eventos que ya se estaban generando (filesystem) — no es un evento
`public_share_accessed` generado por `NetworkCollector`. Ningún script del guion
actual produce ese tipo de evento.

Esto es un gap real de **RF-01/HU-01**, que enumera explícitamente el colector de
red ("contexto de IP/red corp") como parte de la captura esperada del agente.

Otros dos comportamientos no ejercitados, transversales a los 3 colectores:

- **Umbrales runtime (`PUT /config/umbrales`)**: ningún script del guion lo toca
  nunca. Escena 4 solo ejercita `/config/acciones`. RF-13/RF-14/RF-16 (modificar
  umbral, aplicar sin reinicio) quedan sin demostración, orgánica o forzada.
- **Decaimiento temporal como feature deliberado**: aparece solo como efecto
  lateral no buscado en la escena 3 (el score puede bajar entre lecturas de poll,
  documentado como hallazgo #4 de `sesiones_22.md`, motivo del fix de "máximo
  histórico" en `sesiones_23.md`). Ninguna escena lo muestra a propósito (ej.:
  pausar actividad y mostrar el score bajar antes de retomarla).

**Viabilidad de cierre**:
- `NetworkCollector`: **demostrable de forma controlada y reproducible**. A
  diferencia del caso Outlook (impredecible por comportamiento propio de la app de
  terceros), acá el bloqueo es de guion, no de estabilidad: bastaría con que el
  proceso marcado (`demo_exfil` o el auxiliar) abra una conexión saliente real
  determinística (ej. un socket a un host/puerto fijo controlado por el propio
  script), sin depender de ningún software externo con comportamiento propio. No
  se evalúa acá implementación, pero el mecanismo de captura (`NetworkCollector`,
  diff de snapshots `(pid, ip, puerto)`) ya existe y es igual de determinista que
  `FileSystemCollector`.
- Umbrales runtime: controlado y reproducible — mismo patrón ya usado por
  `catalogo_acciones.py` para acciones, aplicado a `/config/umbrales` en vez de
  `/config/acciones`. Sin dependencias externas.
- Decay como feature deliberado: controlado y reproducible — es cuestión de guion
  (pausar N minutos entre dos lecturas), no de estabilidad; el propio `vida_media_dias`
  ya está calibrado y documentado (`config_score_hibrido.json`).

---

## 3) RF/HU de CU-01/CU-02 sin ninguna escena, ni indirecta

De los RF/HU del catálogo en foco del 50% (CU-01 y CU-02), estos quedan sin tocar
por ninguna de las 4 escenas actuales, ni siquiera como efecto colateral:

| RF/HU | Descripción | Tocado indirectamente? |
|---|---|---|
| RF-03/HU-02 | Continuar monitoreo si falla el envío a la API | No — ninguna escena simula caída/timeout de la API |
| RF-06/HU-03 (como feature demostrado) | Decaimiento temporal del riesgo | No de forma deliberada (ver punto 2) |
| RF-12/HU-05 | Dashboard lista/filtra usuarios por riesgo en tiempo real | No — vive fuera del guion scripteado, es navegación manual de UI |
| RF-13/HU-06 | Modificar **umbral numérico** existente | No — escena 4 solo toca mapeo nivel→acción, nunca `/config/umbrales` |
| RF-15/HU-06 | Validación de consistencia (rangos no solapados, acciones reconocidas) | No — ningún script intenta un PUT inválido |
| RF-17/HU-07 | Historial de versiones de políticas (auditoría) | No — ningún script lee ese endpoint |

**Viabilidad de cierre, por ítem**:
- RF-03 (resiliencia a caída de API): controlado y reproducible — se puede bajar la
  API a propósito entre dos ciclos del agente y mostrar que sigue coleccionando
  localmente. Es determinístico (el investigador controla el corte), a diferencia
  de una app de terceros con comportamiento propio.
- RF-06 (decay deliberado): igual que en el punto 2, controlado y reproducible.
- RF-12 (dashboard listar/filtrar): controlado, pero **no es una escena scripteada
  reproducible por código** — es interacción manual de UI en vivo. Viable para
  grabar, pero fuera del patrón de "script + verificación" que tienen las otras 4
  escenas; no aplica la misma vara de reproducibilidad automática.
- RF-13/RF-15 (umbral numérico + validación): controlado y reproducible, mismo
  patrón que `catalogo_acciones.py` pero apuntando a `/config/umbrales`; RF-15
  específicamente pide mostrar un PUT que la API **rechace** (rangos solapados o
  acción inexistente) — igual de determinístico, es un caso negativo controlado.
- RF-17 (historial de políticas): controlado y reproducible **si el endpoint de
  auditoría ya existe y devuelve datos reales** — no se verificó en esta sesión si
  hay historial ya acumulado en el ambiente de grabación o si necesitaría
  sembrarse antes (mismo tipo de cuidado que ya documentó
  [[historial-scores-truncated]] para otro endpoint). Marcarlo como "a confirmar",
  no como bloqueado.

Ningún ítem de esta lista tiene el problema de impredecibilidad de Outlook (que era
específicamente comportamiento espontáneo de un proceso de terceros fuera de
control del guion). Todos los gaps de CU-01/CU-02 son de **guion no escrito
todavía**, no de inestabilidad de la fuente de eventos.

---

## Tabla de cobertura completa

Leyenda: 🟢 orgánico · 🟡 forzado (vía PUT, no resultado natural del score) ·
🔴 sin cobertura, ni directa ni indirecta.

| RF/HU | CU | Esc.1 | Esc.2 | Esc.3 | Esc.4 | Viabilidad de cierre si 🔴/🟡ᵍᵃᵖ |
|---|---|---|---|---|---|---|
| RF-01/HU-01 (colector filesystem) | CU-01 | 🟢 | 🟢 | — | — | — |
| RF-01/HU-01 (colector apps) | CU-01 | — | — | 🟢 | — | — |
| RF-01/HU-01 (colector red) | CU-01 | 🔴 | 🔴 | 🔴 | 🔴 | Controlado/reproducible — falta guion con conexión saliente real |
| RF-02/HU-02 (envío seguro baja latencia) | CU-01 | 🟢 (implícito) | 🟢 | 🟢 | 🟢 | — |
| RF-03/HU-02 (resiliencia a falla de envío) | CU-01 | 🔴 | 🔴 | 🔴 | 🔴 | Controlado/reproducible — cortar API a propósito entre ciclos |
| RF-04 (recupera historial al recibir evento) | CU-01 | 🟢 (implícito) | 🟢 | 🟢 | 🟢 | — |
| RF-05 (score dinámico IA) | CU-01 | 🟢 | 🟢 | 🟢 | 🟢 | — |
| RF-06/HU-03 (decay, deliberado) | CU-01 | 🔴 | 🔴 | 🔴 (incidental, no deliberado) | 🔴 | Controlado/reproducible — pausa deliberada entre lecturas |
| RF-07 (score vs umbral) | CU-01 | 🟢 (implícito) | 🟢 | 🟢 | 🟢 | — |
| RF-08/HU-03 (`accion_id=alertar`) | CU-01 | 🟢 | — | 🟢 | 🟡/🟢 | — |
| RF-08/HU-03 (`accion_id=terminar_procesos`) | CU-01 | — | 🟢* | — | 🟡 | *sujeto a caveat de override — ver Q1 |
| RF-08/HU-03 (`accion_id=terminar_y_denegar`) | CU-01 | — | 🟢* | — | 🟡 | *mismo caveat |
| RF-08/HU-03 (`accion_id=denegar_carpeta`) | CU-01 | — | — | — | 🟡 | Estructural — ningún nivel del mapeo default la dispara |
| RF-08/HU-03 (`accion_id=suspender_proceso`) | CU-01 | — | — | — | 🟡 | Estructural — ídem |
| RF-08/HU-03 (`accion_id=notificar_admin`) | CU-01 | — | — | — | 🟡 | Estructural — ídem |
| RF-09 (registro para dashboard) | CU-01 | 🟢 (implícito) | 🟢 | 🟢 | 🟢 | — |
| RF-10/HU-04 (ejecución local: terminar_procesos) | CU-01 | — | 🟢* | — | (dry-run en catálogo) | *mismo caveat de Q1 |
| RF-10/HU-04 (ejecución local: denegar_carpeta) | CU-01 | — | — | — | 🔴 (dry-run, no ejecución real) | Mismo gap estructural que arriba |
| RF-10/HU-04 (ejecución local: suspender_proceso) | CU-01 | — | — | — | 🔴 (dry-run) | Ídem |
| RF-11/HU-04 (confirmación de ejecución) | CU-01 | — | 🟢 | — | — | — |
| RF-12/HU-05 (dashboard listar/filtrar) | CU-02 | 🔴 | 🔴 | 🔴 | 🔴 | Controlado pero es UI manual, no scripteable igual que el resto |
| RF-13/HU-06 (modificar umbral numérico) | CU-02 | 🔴 | 🔴 | 🔴 | 🔴 | Controlado/reproducible — falta script análogo a catalogo_acciones apuntando a `/config/umbrales` |
| RF-13/HU-06 (mapeo nivel→acción) | CU-02 | — | — | — | 🟡 (forzado, ese es el objetivo del script) | — |
| RF-14/HU-06 (PUT dedicado en vivo — acciones) | CU-02 | — | — | — | 🟢 (el PUT en sí se ejecuta y aplica) | — |
| RF-14/HU-06 (PUT dedicado en vivo — umbrales) | CU-02 | 🔴 | 🔴 | 🔴 | 🔴 | Mismo gap que RF-13 |
| RF-15/HU-06 (validación de consistencia) | CU-02 | 🔴 | 🔴 | 🔴 | 🔴 | Controlado/reproducible — caso negativo, PUT inválido a propósito |
| RF-16/HU-06 (aplica sin reinicio) | CU-02 | — | — | — | 🟢 (implícito en cómo corre el script) | — |
| RF-17/HU-07 (historial/auditoría de políticas) | CU-02 | 🔴 | 🔴 | 🔴 | 🔴 | A confirmar si el endpoint tiene datos ya sembrados antes de asumir "controlado" |

CU-03 (reentrenamiento) y CU-04 (cold-start) quedan fuera de esta tabla — confirmado
fuera de foco del 50% por `docs/general/estado_casos_de_uso.md`, y CU-04 sin código
en absoluto todavía.

---

## Resumen ejecutivo

Ningún gap encontrado tiene el problema de impredecibilidad que forzó a descartar
`outlook.exe` (comportamiento espontáneo de software de terceros fuera de control
del guion). Todos son controlados y reproducibles porque dependen de mecanismos que
el propio guion ya maneja hoy (config vía PUT, timing de scripts, cortes
deliberados) — la única salvedad real es RF-17 (auditoría de políticas), que
depende de si el ambiente de grabación ya tiene historial sembrado, algo a
confirmar y no a asumir.

Priorización sugerida si se decide cerrar gaps (sin implementar nada todavía):

1. **Caveat de Q1** (verificar `GET /config/acciones` antes de grabar escena 2) —
   costo cero, resuelve el riesgo más inmediato de que la demo grabada no coincida
   con lo esperado.
2. **`NetworkCollector` sin ejercitar** — gap más visible del catálogo (RF-01
   explícitamente menciona "red"), y el mecanismo de captura ya existe y es
   determinístico.
3. **Umbrales runtime (RF-13/14/15)** — CU-02 es la mitad del alcance del 50% y hoy
   solo tiene cubierto el lado de acciones, no el de umbrales numéricos.
4. **`denegar_carpeta`/`suspender_proceso`/`notificar_admin` orgánicas** — gap
   estructural del mapeo default, no resoluble sin decisión de guion o de config;
   igual de válido dejarlas como "catálogo forzado" (lo que ya hace la escena 4 y
   lo declara explícitamente) si no se justifica una escena nueva solo para esto.
5. RF-03 (resiliencia), RF-06 (decay deliberado), RF-15 (validación negativa),
   RF-17 (auditoría) — menor prioridad narrativa, mismo nivel de viabilidad técnica.
