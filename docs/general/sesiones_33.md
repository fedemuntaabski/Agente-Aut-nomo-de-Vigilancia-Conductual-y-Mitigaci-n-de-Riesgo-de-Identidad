# Sesión 33 — Diagnóstico screenshot Escena 4 + banner de transición + `accion_id` vs `notif_niveles`

Fecha: 2026-08-17. Origen: screenshot del dashboard (tabla de eventos,
~11:00 AM) con `nivel=Medio -> accion_id=suspender_proceso`,
`nivel=Crítico -> accion_id=denegar_carpeta` y `notificar_admin` como valor
de `accion_id` — mapeo distinto de `ACCIONES_DEFAULT`. Pedido: confirmar con
evidencia real (no asumir) si es la Escena 4 operando como se diseñó o el
bug de concurrencia ya conocido (`/config/acciones` global, sin `{uid}`,
`sesiones_25.md`/`sesiones_29.md`); aclarar con cita de código la relación
`accion_id`/`notif_niveles`; hacer notorio en pantalla cuándo la Escena 4
cambia de acción demostrada.

## 1. Origen de los eventos del screenshot — confirmado

Los nombres de archivo del screenshot (`dump_03.tmp`, `dump_04_transicion.dat`,
`dump_05.dat`) y los eventos `python.exe` como `app_enabled`/`app_disabled`
vienen de `scripts/catalogo_acciones.py` (Escena 4), no de otro script:

- `dump_04_transicion.dat` — generado únicamente por
  `catalogo_acciones.correr_pasada()` en el ciclo de transición de país
  (`catalogo_acciones.py:223-234`, condición `if indice == vpn_desde_ciclo`,
  `VPN_DESDE_CICLO_DEFAULT = 4`).
- `dump_03.tmp` / `dump_05.dat` — ciclos delegados a
  `demo_exfil.ciclo_exfiltracion()` (`catalogo_acciones.py:237`, rama
  `else`), que crea `dump_{indice:02d}.dat` y lo renombra a `.tmp`
  (`demo_exfil.py:98-119`).
- `python.exe` app_enabled/app_disabled — `demo_exfil._lanzar_auxiliar()`
  (`demo_exfil.py:88-95`), lanzado dentro de cada `ciclo_exfiltracion`, así
  que también corre dentro de `catalogo_acciones.py`. `caso_bajo_riesgo.py`
  (Escena 1) queda descartado: usa `nota_*.txt`, nunca `dump_*`.

El mapeo del screenshot coincide exactamente con `PASADAS[0]`
(`catalogo_acciones.py:102-105`):
```python
PASADAS = (
    {"bajo": "alertar", "medio": "suspender_proceso", "alto": "terminar_procesos", "critico": "denegar_carpeta"},
    {"bajo": "alertar", "medio": "notificar_admin", "alto": "terminar_y_denegar", "critico": "denegar_carpeta"},
)
```
Es la Escena 4 reconfigurando `/config/acciones` a propósito antes de cada
pasada (`PUT` en `catalogo_acciones.py:156`) — comportamiento diseñado, no
contaminación por concurrencia. `sesiones_32.md` (mismo día) no toca
`catalogo_acciones.py` ni `/config/acciones`, así que tampoco es la causa.

**Conclusión: no es una repetición del bug de `sesiones_25.md`/`sesiones_29.md`.**
Ese bug requiere dos scripts tocando `/config/acciones`/`/config/notificaciones`
en paralelo sin coordinación — acá hay un único script, reconfigurando su
propio namespace global de forma esperada y documentada
(`manual_grabacion_6_escenas.md`, sección Escena 4).

## 2. Estado de `/config/acciones` al momento de revisar

```
GET /config/acciones  (2026-08-17, antes de correr nada)
{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}
```
Coincide con `ACCIONES_DEFAULT` — **sin desvío, no hizo falta revertir**.

## 3. `accion_id` vs `notif_niveles` — desacoplados, con cita de código

`config_store.py:75-82` define los 6 valores válidos de `accion_id`
(incluye `notificar_admin`, validado en `_validate_acciones`,
`config_store.py:105-112`):
```python
ACCIONES_VALIDAS = (
    "alertar", "terminar_procesos", "denegar_carpeta",
    "terminar_y_denegar", "suspender_proceso", "notificar_admin",
)
```
El envío de email (`hybrid_service.py:219`) depende **solo** de
`notif_niveles[nivel_sugerido]`, nunca de `accion_id`:
```python
if get_notif_niveles().get(response.get("nivel_sugerido"), False):
    notificar_admin_si_corresponde(uid, response.get("nivel_sugerido"), ...)
```
`notificar_admin_si_corresponde` (`notifications.py:273-284`) ni siquiera
recibe `accion_id` como parámetro. Confirmado explícitamente en el docstring
de `NotificacionesConfig` (`schemas.py:134-146`):

> "notif_niveles: gate independiente por nivel_sugerido — el mail se dispara
> si notif_niveles[nivel] es True, sin importar que accion_id se haya
> decidido para ese evento (ya no depende de que accion_id ==
> 'notificar_admin'; esa accion sigue existiendo en el catalogo de
> enforcement pero no tiene efecto especial aca)."

**Respuesta citable para el jurado**: `notificar_admin` es uno de los 6
valores válidos de `accion_id` asignables a un nivel vía `PUT
/config/acciones`, pero no dispara nada por sí mismo. El email lo controla
exclusivamente `notif_niveles` (config independiente, `PUT
/config/notificaciones`) — un nivel puede tener `accion_id="alertar"` y
`notif_niveles[nivel]=True` y el mail igual se manda; o `accion_id=
"notificar_admin"` con `notif_niveles[nivel]=False` y no se manda nada.

**Nota aparte** (no requiere cambio de código): el docstring del módulo
`notifications.py:1-6` describe el comportamiento viejo, acoplado a
`accion_id=="notificar_admin"` — desactualizado frente al código real desde
que se introdujo `notif_niveles` como gate independiente. Vale actualizarlo
en una sesión futura, no bloqueante para este diagnóstico.

## 4. Banner de transición de nivel — implementado y verificado en vivo

`catalogo_acciones.py` ya usaba `demo_narracion.banner_escena()`, pero solo
una vez por pasada (anuncio del mapeo completo antes de arrancar). Se agregó
la misma llamada dentro de `_sondear()` cada vez que se detecta un nivel
nuevo con `accion_id` ya conocido:

```python
if nivel != nivel_anterior:
    print(f"  nivel={nivel} score={score.get('risk_score_hibrido')} accion={accion}", flush=True)
    if accion:
        demo_narracion.banner_escena(4, paso, f"AHORA DEMOSTRANDO: {nivel} -> {accion}")
    nivel_anterior = nivel
```

Como el sondeo interno corre cada 0.4s contra un score ya calculado por la
API, el banner aparece en terminal después de que el evento fue procesado —
pero el dashboard sondea cada 7s (`CLAUDE.md`), así que en la práctica el
banner llega bastante antes de que esa fila se refresque visualmente en
pantalla.

**Evidencia real** (corrida completa contra agente PEP real + API local
real, uid `catalogo-acciones-demo`, `--no-notify`, 2026-08-17):

```
ESCENA 4/6 - Paso 2: pasada 1/2 - reconfigurando /config/acciones -> bajo=alertar medio=suspender_proceso alto=terminar_procesos critico=denegar_carpeta
  [01] copiando registros...
  nivel=medio score=60.78 accion=suspender_proceso
ESCENA 4/6 - Paso 2: AHORA DEMOSTRANDO: medio -> suspender_proceso
  ...
  nivel=critico score=97.43 accion=denegar_carpeta
ESCENA 4/6 - Paso 2: AHORA DEMOSTRANDO: critico -> denegar_carpeta
  >> nivel 'critico' alcanzado, cerrando esta pasada.

ESCENA 4/6 - Paso 3: pasada 2/2 - reconfigurando /config/acciones -> bajo=alertar medio=notificar_admin alto=terminar_y_denegar critico=denegar_carpeta
  [01] copiando registros...
  nivel=medio score=60.78 accion=notificar_admin
ESCENA 4/6 - Paso 3: AHORA DEMOSTRANDO: medio -> notificar_admin
  ...
  nivel=critico score=98.10 accion=denegar_carpeta
ESCENA 4/6 - Paso 3: AHORA DEMOSTRANDO: critico -> denegar_carpeta
  >> nivel 'critico' alcanzado, cerrando esta pasada.

accion_id            nivel usado para llegar
--------------------------------------------------
suspender_proceso    medio
alertar              bajo
denegar_carpeta      critico
notificar_admin      medio
  AVISO: no se disparo(n) ['terminar_procesos', 'terminar_y_denegar'].
```

Banner apareció en cada transición real de nivel, en ambas pasadas, con el
`accion_id` correcto por pasada — confirma visualmente que el cambio de
`accion_id` es intencional. `alto` no se observó en ninguna pasada
(`terminar_procesos`/`terminar_y_denegar` no dispararon) — coincide con la
limitación ya documentada en el propio script y en `sesiones_29.md` (nivel
`alto` es ventana transitoria en esta calibración, no un bug de esta sesión).

**Post-corrida**: `GET /config/acciones` y `GET /config/notificaciones`
confirmaron restauración exacta a los valores originales (`finally` de
`catalogo_acciones.py:335-340`, sin cambios). uid `catalogo-acciones-demo`
reseteado, proceso del agente de verificación detenido al terminar.

## 5. Segunda ventana de consola cerca del dashboard — evaluado, no implementado

Idea del autor para reforzar visibilidad: abrir una segunda ventana de
consola grande junto al dashboard, reflejando el mismo texto del banner,
ya que el dashboard no tiene forma de mostrar texto arbitrario sin lógica
nueva en `frontend/`. Evaluado y dejado **fuera de esta sesión** — tocaría
`frontend/` (fuera de alcance de este pedido) o requeriría un mecanismo
adicional (ej. segunda terminal con `tail`/replicación del stdout), no
justificado todavía por el problema real (el banner en la única terminal ya
resuelve la ambigüedad "¿es un bug?"). Queda anotado como mejora a evaluar
si se repite la confusión en una grabación real.

## Archivos modificados

- `scripts/catalogo_acciones.py` — banner de transición dentro de
  `_sondear()`.
- `docs/general/sesiones_33.md` (este documento).

## Verificación corrida

Corrida real completa de Escena 4 (agente PEP real + API local real,
`--no-notify`), evidencia citada arriba. No aplica
`scripts/run_regression_test.py`: no se tocó `hybrid_service.py` ni timing
de eventos, solo output de consola de un script de demo.
