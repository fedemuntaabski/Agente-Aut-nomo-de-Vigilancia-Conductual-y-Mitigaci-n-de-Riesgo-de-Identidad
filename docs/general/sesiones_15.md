# Sesión de trabajo — cierre de 3 cabos sueltos de `sesiones_14.md` (2026-08-09)

Continuación directa de `sesiones_14.md`, dentro de la ventana pre-entrega del 50%
(2026-08-18). Tres objetivos puntuales, sin rediseñar nada: (1) reconciliar una contradicción
entre `sesiones_14.md` §5.1 y el mail real recibido, (2) confirmar en vivo (o por qué no) el
fallback de modelo Gemini ante 429, (3) agregar la lista cruda de eventos como apéndice al mail
con narrativa Gemini, sin sacarla.

Regla dura respetada: nunca se ejecutó `terminar_y_denegar`/`icacls` real. No se tocó
`hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `features.py`, ni el
cooldown/mecanismo SMTP core de `notificar_admin` más allá del cambio puntual del punto 3.

## 1. Reconciliación §5.1 vs. mail real

No había log crudo recuperable de la sesión anterior: grep de `sesion14-gemini-c` en todo el
repo (tracked y untracked, incluyendo los 32 `.log` de `docs/logs/`) solo encuentra el texto ya
pegado en `sesiones_14.md` — ningún archivo de log de esa sesión fue commiteado. Se repitió un
burst chico con trazabilidad completa en vez de intentar reconstruir el original.

**Setup**: API real (`uvicorn app.scoring.main:app --port 8001`), Redis real (Upstash,
`SCORING_FAKE_REDIS=0` según `.env` de raíz), SMTP y Gemini reales. Antes de correr el burst se
inspeccionó la config vigente vía `GET /config/acciones`:

```
{"bajo":"alertar","medio":"notificar_admin","alto":"terminar_procesos","critico":"terminar_y_denegar"}
```

**`medio` → `notificar_admin`, no `bajo`** — este es el mapeo que ya estaba configurado (no se
tocó para esta prueba). Esto ya contradice la premisa de §5.1 ("nivel bajo en ese momento").

`uid=sesion15-verif-a`, burst de 15 eventos `file_accessed` (mismo patrón que sesiones_14.md
§5.1: mismo tipo repetido, para bajar `type_entropy`/`n_distinct_types`), vía `POST /eventos`
directo. Se capturó la respuesta completa (`nivel_sugerido`, `risk_score_hibrido`, `accion_id`)
de cada uno de los 15 eventos, no solo el primero:

| idx | nivel | score | accion_id |
|---|---|---|---|
| 0 | medio | 60.78 | notificar_admin |
| 1 | medio | 61.13 | notificar_admin |
| 2 | medio | 61.91 | notificar_admin |
| 3 | medio | 61.69 | notificar_admin |
| 4 | medio | 63.96 | notificar_admin |
| 5 | medio | 63.86 | notificar_admin |
| 6 | medio | 64.16 | notificar_admin |
| 7 | medio | 64.83 | notificar_admin |
| 8 | medio | 65.33 | notificar_admin |
| 9 | medio | 65.84 | notificar_admin |
| 10 | medio | 65.53 | notificar_admin |
| 11 | medio | 66.29 | notificar_admin |
| 12 | medio | 66.55 | notificar_admin |
| 13 | medio | 67.33 | notificar_admin |
| 14 | medio | 67.44 | notificar_admin |

**El primer evento (idx 0) ya nace en nivel `medio`, score 60.78** — nunca hay un evento en nivel
`bajo` en este burst (con el estado de Redis para un uid nuevo, la cobertura parcial ya arranca
alta). 60.78 redondea a **60.8**, exactamente el score del mail real recibido para
`sesion14-gemini-c` (medio, 60.8). Log de la API confirma que solo el idx 0 mandó mail — el resto
quedó bloqueado por cooldown:

```
2026-08-09 11:54:36 - notificar_admin: narrativa generada con Gemini modelo=gemini-3.1-flash-lite
2026-08-09 11:54:36 - notificar_admin: usando narrativa de Gemini (uid=sesion15-verif-a)
2026-08-09 11:54:40 - notificar_admin: email enviado a fedemunta@gmail.com (uid=sesion15-verif-a)
2026-08-09 11:54:40 - notificar_admin: omitido por cooldown activo (uid=sesion15-verif-a)
... (13 líneas más de "omitido por cooldown activo", una por cada evento 1-14)
```

**Conclusión**: §5.1 describió mal el evento disparador. No es que el mail real haya sido de un
evento posterior por timing/cooldown — es que la oración "nivel bajo en ese momento, por el
mapeo temporal" fue simplemente incorrecta: el mapeo vigente en esa sesión (igual al de ahora,
nunca se cambió) ya era `medio → notificar_admin`, y con `medio` mapeado, el primer evento con
score de cualquier burst similar ya cae en `medio`, nunca en `bajo`. El mail real (medio/60.8)
es consistente con el primer evento del burst, tal como dice el resto de §5.1 ("el primer evento
con score disparó notificar_admin") — solo el nivel citado entre paréntesis estaba mal.
Corregido con nota al pie en `sesiones_14.md` §5.1 (no se reescribió la sección).

Cleanup: `DELETE /usuarios/sesion15-verif-a` → 204, uid descartable no quedó persistido.

## 2. Fallback de modelo Gemini ante 429

**Por lectura de código** (`api/app/scoring/notifications.py:169-244`,
`_generar_narrativa_gemini`): confirmado que únicamente `resp.status_code == 429` (línea 211)
dispara el mecanismo de reintento-y-luego-siguiente-modelo. La secuencia exacta:

1. Por cada `modelo` en `GEMINI_MODELOS` (línea 178, `for modelo in GEMINI_MODELOS`).
2. Ante 429: incrementa `intentos_429`; si quedan reintentos (`GEMINI_MAX_REINTENTOS_429=1`) y
   hay más de 1s de margen contra el deadline de 6s total, espera 1s y reintenta el **mismo**
   modelo (`continue`, línea 216).
3. Si el 429 persiste tras agotar los reintentos, hace `break` (línea 219) — cae al siguiente
   `modelo` del `for`, ahí sí probando `gemini-2.5-flash`.
4. Cualquier otro tipo de falla (`requests.RequestException`, status≠200/429, JSON no parseable,
   texto vacío/corto) hace `return None` inmediato — nunca prueba el siguiente modelo, cae
   directo al fallback mecánico.

Esto ya responde el requisito duro: solo 429 mueve de modelo, ningún otro error.

**Intento en vivo**: 15 llamadas rápidas y consecutivas (~0.1-0.2s entre cada una, ~3s de pared
en total) directo contra `gemini-3.1-flash-lite` (`generateContent`, `maxOutputTokens=5`, prompt
mínimo), fuera del código de `notifications.py` para no gastar los reintentos internos en cada
intento. Resultado: **las 15 devolvieron 200 OK**, ningún 429.

**No se pudo forzar un 429 real de forma barata** — no hay evidencia de un rate-limit por minuto
visible con este volumen bajo (15 llamadas en ~3s), más allá del límite diario ya documentado en
`sesiones_14.md` §1 (que si se agota tumbaría el resto de las pruebas de notificaciones reales
para lo que queda de la sesión). No se escaló el intento (más llamadas o ráfagas más agresivas)
para no arriesgar esa cuota diaria compartida con el resto del trabajo de notificaciones. **El
fallback de modelo ante 429 queda confirmado solo por lectura de código, no probado en vivo** —
razón: el volumen necesario para gatillar un 429 real (si existe un límite por minuto) es
desconocido y no vale la pena arriesgar la cuota diaria de `GEMINI_API_KEY` para descubrirlo.

## 3. Apéndice de eventos crudos en el mail con narrativa Gemini

Cambio en `api/app/scoring/notifications.py`, rama de narrativa exitosa dentro de
`notificar_admin_si_corresponde`:

```python
if narrativa:
    logger.info("notificar_admin: usando narrativa de Gemini (uid=%s)", uid)
    cuerpo_lineas = [
        encabezado,
        score_linea,
        "",
        narrativa,
        "",
        "Eventos considerados para este analisis:",
        _formatear_eventos_recientes_desde(eventos),
    ]
else:
    ...  # rama fallback mecánico, sin cambios — ya traía la lista, no se duplica
```

Reusa `eventos` (ya obtenido una sola vez con `list_recent_events(uid)`) y
`_formatear_eventos_recientes_desde` (mismo formato de bullets `HH:MM:SS - tipo: detalle` que ya
existía desde `sesiones_13.md`) — cero funciones nuevas, cero relectura de Redis.

**Verificación en vivo**: el burst del punto 1 (`uid=sesion15-verif-a`, evento idx 0) ya pasó por
esta rama y mandó el mail real (log confirma `usando narrativa de Gemini` + `email enviado`). El
cuerpo enviado no queda loguead completo (mismo límite que en sesiones anteriores — el código no
guarda el texto del mail, solo loguea que se mandó), así que se reconstruyó el cuerpo exacto con
una segunda llamada aparte, sin mandar mail, mismo código
(`_generar_narrativa_gemini` + el mismo armado de `cuerpo_lineas` de arriba) y los mismos eventos
ya persistidos — mismo patrón usado en `sesiones_14.md` §5.1 para su narrativa. La única
diferencia frente al mail real: esta reconstrucción no pasó por el `lifespan` de arranque de la
API (se importó el módulo directo, sin levantar el server completo), así que `_rango_nivel`
devolvió `None` y la línea de score no incluye la frase "dentro del rango medio (40-70)" que sí
debería tener el mail real (esa rama de código no se tocó, y el server real sí tenía los
artefactos cargados al momento de mandar el mail real). El resto es representativo del contenido
real:

```
Asunto: [UEBA] sesion15-verif-a nivel=medio score=60.77923666612298
---
El usuario sesion15-verif-a alcanzo un nivel de riesgo medio a las 14:54 UTC.
score 60.8 sobre 100.

El sistema ha detectado una actividad inusual asociada al usuario sesion15-verif-a, la cual se
caracteriza por una secuencia sostenida y repetitiva de accesos a archivos en un intervalo de
tiempo muy breve. Este comportamiento se desvía del perfil histórico del usuario, ya que muestra
una falta de diversidad en las acciones ejecutadas, limitándose exclusivamente a una tarea
monótona de lectura o apertura de documentos. Debido a esta rigidez en su patrón de uso, que
contrasta significativamente con su comportamiento habitual, el motor de seguridad ha asignado
un nivel de riesgo medio a esta sesión.

Eventos considerados para este analisis:
  - 14:54:51 - acceso a archivo
  - 14:54:50 - acceso a archivo
  - 14:54:49 - acceso a archivo
  - 14:54:48 - acceso a archivo
  - 14:54:48 - acceso a archivo
  - 14:54:47 - acceso a archivo
  - 14:54:46 - acceso a archivo
  - 14:54:45 - acceso a archivo
  - 14:54:44 - acceso a archivo
  - 14:54:43 - acceso a archivo
  - 14:54:42 - acceso a archivo
  - 14:54:42 - acceso a archivo
  - 14:54:41 - acceso a archivo
  - 14:54:40 - acceso a archivo
  - 14:54:33 - acceso a archivo
```

Confirma las tres partes en orden pedido: encabezado, narrativa de Gemini, apéndice técnico con
la lista cruda — sin perder ninguna de las dos.

**Pendiente de confirmación manual**: esta transcripción es una reconstrucción fiel pero no
byte-exacta (mismo motivo documentado en sesiones_14.md — el código no persiste el cuerpo
enviado). Si se quiere el texto 100% literal tal cual llegó a la bandeja
(`fedemunta@gmail.com`, mail del 2026-08-09 ~11:54 hora local del server / 14:54 UTC,
`uid=sesion15-verif-a`), hace falta revisarlo directamente ahí — no fue posible desde este
entorno.

### 3.1 Mail no llegó a la bandeja — diagnóstico

El autor confirmó que **ningún mail llegó** a `fedemunta@gmail.com` (ni el de `sesion15-verif-a`
ni ninguno de sesiones anteriores mencionado en esta revisión). Se investigó si es un bug
introducido por el cambio del punto 3 o algo preexistente.

**Diagnóstico SMTP crudo** (fuera de `notifications.py`, `smtplib` con `set_debuglevel(1)`,
mismas credenciales `SMTP_*` reales de `api/.env`): la conversación completa con
`live.smtp.mailtrap.io:587` muestra que el servidor **acepta y encola el mensaje sin error**:

```
send: 'mail FROM:<hello@demomailtrap.co> size=270'
reply: b'250 2.1.0 Ok'
send: 'rcpt TO:<fedemunta@gmail.com>'
reply: b'250 2.1.5 Ok'
send: 'data' ... contenido ...
reply: b'250 2.0.0 Ok: queued as b94d2710-9403-11f1-0040-f1edbf0bf920'
```

Repetido con un segundo burst (`uid=sesion15-verif-b`, mismo patrón, mismo mapeo `medio` →
`notificar_admin`, primer evento medio/60.9 → `notificar_admin` → Gemini → `email enviado a
fedemunta@gmail.com`, resto de eventos bloqueado por cooldown, evento final `alto`/70.4 solo
decide `terminar_procesos` sin ejecutarlo — la API nunca ejecuta acciones, y no había agente
corriendo): mismo resultado, `send_message()` no tira excepción, servidor SMTP acepta.

**Conclusión**: el código de `notificar_admin_si_corresponde` funciona como se espera — arma el
mail, autentica, y el servidor SMTP de Mailtrap responde `250 Ok: queued`. Esto **no es un bug
introducido por el cambio del punto 3** (el diagnóstico crudo con un mail de prueba, sin pasar
por `notifications.py` en absoluto, tiene el mismo resultado). El problema está en la etapa
posterior a "aceptado por el servidor SMTP" — fuera del alcance de lo que el código de este repo
controla. Candidatos, de mayor a menor probabilidad, sin poder confirmar cuál aplica desde este
entorno (no hay acceso al dashboard de Mailtrap ni a la bandeja real):

1. **Dominio de envío no verificado** — ya advertido en el comentario de `api/.env` línea 8-10:
   "modo test (dominio no verificado -> solo llega a la direccion de prueba de tu cuenta
   Mailtrap)". `SMTP_FROM=hello@demomailtrap.co` es el dominio demo de Mailtrap, no uno propio
   verificado — es consistente con que el servidor acepte (`250 queued`) pero la entrega real a
   una casilla arbitraria (`fedemunta@gmail.com`) quede restringida a nivel de cuenta,
   silenciosamente, sin que el protocolo SMTP lo refleje.
2. Filtro de spam/promociones de Gmail — no descartable sin revisar la casilla directamente.
3. El dashboard de Mailtrap (Sending → Email Log) tiene el estado real de entrega para los IDs de
   mensaje encolados arriba — es la única forma de confirmar con certeza cuál de las dos
   anteriores aplica, y no es accesible desde este entorno (requiere login web).

**Acción recomendada para el autor** (no ejecutable desde acá): revisar spam/promociones en
Gmail, y si no está ahí, entrar al dashboard de Mailtrap y verificar el estado de entrega del
mensaje `b94d2710-9403-11f1-0040-f1edbf0bf920` (o los de `sesion15-verif-b`) en el Email Log, y
si corresponde, verificar un dominio propio en Mailtrap en vez de usar `demomailtrap.co`.

## Archivos tocados

- `api/app/scoring/notifications.py` — apéndice de eventos en la rama de narrativa Gemini (punto 3).
- `docs/general/sesiones_14.md` — nota al pie de §5.1 (punto 1).
- `docs/general/sesiones_15.md` — este documento (nuevo).
