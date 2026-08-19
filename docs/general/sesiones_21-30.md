# Sesiones transversales — resumen consolidado 21-30

Resumen consolidado de `sesiones_21.md` a `sesiones_30.md` (2026-08-16), reemplazando esos 10
archivos individuales. Cubre el resto de la saga de escenas de demo adicionales: validación,
descarte de `outlook.exe`, inventario de cobertura, cierre de gaps de config, escena de red,
escena de umbrales, y la consolidación final en un manual único de grabación. Cada sesión: qué se
hizo, bug encontrado y resolución, decisión que quedó tomada. Donde una sesión posterior corrige a
una de este rango, se indica explícitamente.

## Sesión 21 (2026-08-16) — Revisión de un "fix pendiente" que no hacía falta

Pedido: reemplazar llamadas a `curl` en `caso_app_no_monitoreada.py` (anotadas como pendiente en
`sesiones_20.md` §4) por `requests` directo. **Hallazgo: el script ya usaba `requests` en las 3
llamadas a la API desde su creación** — `git log --follow -p` confirmó cero rastro de
`curl`/`subprocess` en todo el historial del archivo. La frase de `sesiones_20.md` mezclaba dos
fuentes distintas: el polling del script (siempre fue `requests`) y comandos manuales del autor en
otra terminal durante la validación (esos sí generaban `curl.exe`/`bash.exe`, pero viven fuera del
repo). Confirmado con el autor antes de tocar nada: cierre sin cambios de código. Pendiente real
si se quiere eliminar el ruido: es un ajuste de procedimiento de grabación, no de código.

## Sesión 22 (2026-08-16) — Validación con `outlook.exe` real: descartado por impredecible

Repite el escenario de la sesión 20 con el marcador real (`outlook.exe`) en vez del stand-in
Notepad, para confirmar si el guion seguía siendo realista. **Conclusión: no** — no por diseño del
score, sino por el ciclo de vida del proceso real de Outlook. 4 hallazgos: (1) el primer arranque
en la máquina generó una ráfaga de 11 eventos en 8s por creación de perfil/indexado, no comparable
a un ciclo limpio; (2) el cold-start ya aterrizaba cerca de "medio" antes de tocar Outlook siquiera
(purgado con `DELETE` completo, no residuo); (3) Outlook flapeaba solo minutos después de "cerrado"
sin acción del operador (relanzamientos de Click-to-Run, no depurado a fondo); (4) el poll de 2s
del script podía perderse por completo la ventana de "medio" por transiciones más rápidas que el
intervalo. Recomendación sin aplicar cambios: volver a `notepad.exe` como marcador estable —
**aplicado en `sesiones_23.md`**.

## Sesión 23 (2026-08-16) — Vuelta a `notepad.exe`, reencuadre narrativo, fix de polling

**Aplica la recomendación de `sesiones_22.md`**. Marcador default vuelto a `notepad.exe`, con un
hallazgo no pedido pero necesario: `notepad.exe` nunca estuvo en la allowlist de marcadores del
agente, así que el comando impreso por el script necesitaba `--app-marker notepad.exe` explícito
o la escena quedaba muda. Reencuadre narrativo: docstring/prints dejan de asumir un cliente de
correo ("acceso a una aplicación fuera del inventario de recursos vigilados"). **Fix del bug de
polling identificado en `sesiones_22.md` hallazgo #4**: la condición de corte pasó de "solo la
lectura actual" a "máximo nivel visto hasta ahora", cubriendo el caso de una lectura intermedia
que alcanzó el objetivo pero ya decayó para la siguiente consulta. Validación E2E: 108.1s hasta
"medio" con ~55 ciclos automatizados, sin cuelgues ni comportamiento inesperado.

## Sesión 24 (2026-08-16) — Inventario de cobertura: guion de demo vs. catálogo RF/HU/CU

Sesión de research puro, sin cambios de código. Cruza las 4 escenas de demo existentes contra el
catálogo completo de RF/HU/CU y responde 3 preguntas de gaps. Hallazgos principales: (1) de las 6
acciones de enforcement, solo `alertar` está garantizado como orgánico hoy — `terminar_procesos` y
`terminar_y_denegar` dependen de que el override `alto→alertar` (ya visto en `sesiones_20.md`) no
esté activo al grabar; `denegar_carpeta`/`suspender_proceso`/`notificar_admin` **nunca** se
disparan de forma orgánica con el mapeo default, es un gap estructural, no de reproducibilidad. (2)
`NetworkCollector` nunca se ejercita en ninguna escena — el "VPN" de `demo_exfil.py` siempre fue
metadata sobre eventos de filesystem, nunca una conexión de red real; gap real de RF-01/HU-01. (3)
umbrales runtime (`/config/umbrales`) nunca se tocan en ningún script, solo el mapeo de acciones.
Ningún gap tiene el problema de impredecibilidad de Outlook — todos son controlados y reproducibles
por diseño de guion. Prioridad sugerida: (1) verificar `/config/acciones` antes de grabar — **hecho
en `sesiones_25.md`**; (2) escena de `NetworkCollector` — **hecho en `sesiones_26.md`**; (3) escena
de umbrales — **hecho en `sesiones_27.md`**.

## Sesión 25 (2026-08-16) — Cierre del override `alto→alertar` en Redis real

**Cierra el bloqueante ya diagnosticado desde `sesiones_20.md` y reconfirmado en `sesiones_24.md`
Q1**. `GET /config/acciones` confirmó el override todavía activo más de 5 días después sin que
nadie lo revirtiera (`{"alto":"alertar"}` en vez del default `terminar_procesos`). `PUT` aplicado
con el default exacto, reconfirmado con un segundo `GET` independiente. Impacto evaluado: el
`accion_id` queda congelado por evento al momento de procesarlo, así que el fix no contamina
retroactivamente nada ya grabado — Escena 3 no estaba afectada (nunca dependía de `alto`), Escena 2
sí estaba bloqueada y queda desbloqueada para la próxima corrida. Pendiente explícito dejado para
después: correr `demo_exfil.py` una vez con el mapeo corregido para confirmar en vivo que Escena 2
muestra `terminar_procesos` orgánicamente.

## Sesión 26 (2026-08-16) — Escena nueva: `NetworkCollector` / `public_share_accessed`

**Cierra el gap de `sesiones_24.md`** (colector de red sin ejercitar). `scripts/caso_conexion_red.py`
nuevo: levanta un listener TCP local por loopback y se conecta a sí mismo (sin terceros, cero
comportamiento impredecible), puerto nuevo por ciclo para garantizar una tupla `(pid,ip,puerto)`
siempre nueva. **Bug real encontrado y corregido durante la validación**: el preflight
(`marcador_en_uso()`) se autobloqueaba porque el propio cmdline del agente arrancado con
`--process-marker caso_conexion_red.py` contiene ese string como valor de argumento — fix excluyendo
del chequeo cualquier proceso cuyo cmdline contenga `agent.main`. Validación E2E real: sin VPN,
nivel `medio` estable (34 eventos reales confirmados); con VPN desde ciclo 13, llegó a `alto`, con
el caveat honesto de que esa lectura puntual no aísla limpiamente la atribución (puede haber
contaminación de `ProcessCollector`, no de `NetworkCollector` — su filtro por proceso se sostuvo).
Pendiente antes de grabar: repetir la corrida con VPN en un entorno sin procesos de diagnóstico
paralelos.

## Sesión 27 (2026-08-16) — Escena nueva: `PUT /config/umbrales` (RF-13/14/15/16)

**Cierra el segundo gap de `sesiones_24.md`** (umbral numérico nunca ejercitado, solo el mapeo de
acciones). `scripts/demo_umbrales_config.py` nuevo, HTTP real contra Redis real. Secuencia:
`PUT` válido (perturba el límite bajo/medio, recalculado del valor real leído, no hardcodeado) →
`GET` confirma aplicado sin reinicio (RF-16) → `PUT` inválido fuerza solape medio/alto → rechazado
con 400 y mensaje exacto de validación (RF-15) → restaurado en `try/finally`. Verificado en vivo
contra Redis real con valores exactos capturados: RF-13/14/15/16 y la mitad de CU-02 que faltaba
quedan demostrados con evidencia real, sin editar.

## Sesión 28 (2026-08-16) — Polish de las 6 escenas + hallazgo crítico de notificaciones

Objetivo: narración uniforme, deep-link al dashboard, y resolver 3 casos sin analogía visual
(conexión de red por loopback, umbrales en dashboard, bug de bookkeeping de Escena 4). **Bug real
encontrado y corregido**: `catalogo_acciones.py` guardaba solo el primer `accion_id` visto por
nivel (la API fuerza `alertar` para eventos no-archivo en usuarios nuevos, y el primer evento casi
siempre cae ahí) — la tabla final mostraba 4/6 acciones aunque eventos posteriores sí recibían el
`accion_id` real. Fix: sobreescribir con el último valor visto, no el primero — confirmado 6/6 tras
el fix. **Hallazgo crítico, no resuelto, deja la demo "no apta para grabar"**: (1)
`SCORING_FAKE_REDIS='0'` en el entorno hacía que el modo "default" de 2 scripts (documentado como
"no toca infraestructura") en realidad pegara contra Redis real; (2) `notif_niveles` en Redis real
tenía `alto=True` además de `medio=True` (default documentado, sin rastro de cuándo se activó) —
efecto lateral real: se enviaron 4 emails reales sin querer durante la depuración del hallazgo.
Ambos puntos quedaron para decisión del autor.

## Sesión 29 (2026-08-16) — Escenas 1 y 4 a agente real; límite 4/6 de Escena 4 documentado

**Responde al bloqueo de `sesiones_28.md`**: el autor priorizó acción real del agente sobre
precisión de timing. El modo `--real` opcional de Escenas 1 y 4 se elimina — ambas pasan a ser
real-only, lo que además resuelve de raíz el hallazgo #1 de `sesiones_28.md` (ya no hay modo fake
ambiguo). Escena 1 reescrita completa con agente real: nunca cruzó a alto/crítico, como se espera.
Escena 4 rediseñada con agente real: **4 iteraciones reales documentadas en el propio docstring**
antes de aceptar que "alto" no aparece de forma confiable dentro de esa escena (transición de país
demasiado abrupta, mismo fenómeno confirmado independientemente en Escena 2 esta misma sesión) —
conclusión aceptada sin forzar una 5ª iteración, resultado final: 4/6 acciones demostrables de
forma confiable dentro de Escena 4, más `terminar_procesos` cubierto por Escena 2. `--no-notify`
agregado a `demo_exfil.py`, verificado con mock y con `GET/PUT` reales. `notif_niveles.alto=True`
sigue sin decidirse (mismo hallazgo de `sesiones_28.md`, no resuelto). Preguntas abiertas para el
autor, sin resolver: revertir `notif_niveles.alto`, si Escena 4 entra al guion final sabiendo que
es 4/6, si agregar un login como Escena 0.

## Sesión 30 (2026-08-16) — Manual final de grabación consolidado + verificación de transparencia

Sesión de documentación y verificación de solo lectura, sin ejecutar ningún script. Consolida
`docs/general/hoja_comandos_demo_grabada.md` (fragmentado, con secciones contradictorias entre sí
— puerto 8001 vs 8002, Escenas 1/4 descritas como simuladas en una sección y como agente real en
otra sin corregirse) en un documento único nuevo, `docs/general/manual_grabacion_6_escenas.md`. El
archivo viejo se marca "SUPERSEDIDO" en el encabezado, no se borra. Agrega advertencia de
concurrencia: `/config/acciones` y `/config/notificaciones` son namespaces globales en Redis, no
por-uid — nunca correr dos scripts que toquen esa config al mismo tiempo. Investigación de código
(sin poder correr un browser en el entorno) confirma qué expone realmente el dashboard: score,
nivel, cobertura, XAI básica por z-score y tabla de eventos crudos — sin desglose visual de
IsolationForest vs. LSTM por separado. Las mismas preguntas abiertas de `sesiones_29.md` quedan sin
resolver, más una cuarta (si agregar una Escena 7 de historial/auditoría de políticas).
