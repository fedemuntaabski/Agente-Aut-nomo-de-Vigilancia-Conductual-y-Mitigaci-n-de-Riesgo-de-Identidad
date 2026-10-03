# Manual operativo de demo — entrega 18/08/2026

Runbook del día. No reemplaza `docs/general/guion_demo_50porciento_1.md` (que sigue siendo la
referencia de contenido, talking points y tabla de corridas) — este documento es la secuencia
de comandos/acciones a ejecutar, en orden, con qué esperar y qué hacer si algo no sale.

Escenario base: el guion original (escalamiento de score, columna Acción en `/alertas`, mención
RF-11 por video). Agregado de esta entrega: notificación por mail con debounce por uid y
contenido enriquecido (`sesiones_10.md`), disparada orgánicamente durante la demo — ya no
requiere un paso manual aparte (ver Escena 6).

Confirmado en dry-run del 2026-08-08 (`sesiones_9.md`): el guion corre punta a punta sin roces.
Confirmado de nuevo en `sesiones_10.md` con el mapeo `medio→notificar_admin` y el debounce ya
integrados. Este manual documenta ese flujo ya validado.

**Cambio posterior (esta sesión, `parte_a_historial_y_parte_b_notif_independiente.md`):** el
disparo del mail dejó de depender de que `accion_id` resultante sea `notificar_admin` — ahora es
un tick independiente por nivel (`notif_niveles`, `GET/PUT /config/notificaciones`), para que la
notificación no compita con la acción de enforcement. El default (`medio: true`, resto `false`)
preserva el comportamiento orgánico que este manual ya documentaba; `notificar_admin` sigue
existiendo en `/config/acciones` pero ya no tiene ningún efecto especial sobre el mail.

## 1. Checklist previo (T-30 min)

- [ ] Leer `docs/general/puntos_criticos_demo.md` — preguntas esperadas del jurado, cómo
      responderlas con criterio, y qué verificar antes del día (incluye un hallazgo de
      seguridad urgente sobre `api/.env.example` que no depende de esta demo pero conviene
      resolver antes del 18/08).
- [ ] Usar el venv de **raíz** (`.venv/Scripts/python.exe`), no `.venv-api`. Todos los comandos de
      este manual asumen ese intérprete.
- [ ] Cerrar aplicaciones de fondo que disparen `app_markers` del `AppAccessCollector` (OneDrive,
      Dropbox, clientes de mail, navegadores no necesarios) — reduce ruido en la curva de score.
      No es obligatorio pero sí recomendado (`guion_demo_50porciento_1.md` línea 53).
- [ ] Confirmar `C:\PFI_DEMO\confidencial` existe y está **vacía**.
- [ ] `DELETE /usuarios/demo-pfi` (con `X-API-Key` admin) — limpiar cualquier uid de prueba viejo
      antes de arrancar. Repetir para cualquier otro uid de ensayo que haya quedado (ej.
      `ensayo-pep`, `demo-baseline` si se usó en un ensayo previo).
- [ ] Levantar la API: `cd api && uvicorn app.scoring.main:app --port 8001` (con el venv de raíz).
      Tarda ~25-30s en arrancar por la carga de TensorFlow/LSTM — no asumir que colgó si no
      responde en los primeros segundos.
- [ ] `GET /health` → confirmar `"redis_modo":"real"` y `"postgres_ok":true`. Si sale `fake` o
      `postgres_ok:false`, ver troubleshooting §2.4 (`.env` shadowing) antes de seguir. Si el
      problema es de red y no hay tiempo para diagnosticar, `SCORING_FAKE_REDIS=1` es el plan B
      instantáneo (implica perder el historial real de Postgres para esa corrida, aceptable en
      emergencia).
- [ ] Levantar el frontend: `cd frontend && npm run dev` (Vite, puerto 5173 por default). Paso
      agregado en esta revisión — no estaba en ninguna versión anterior de este manual, aunque la
      Escena 4 siempre asumió el dashboard visible.
- [ ] Loguearse en el dashboard (usuario `admin` con la `ADMIN_PASSWORD` propia de `.env`; sin ella el login se rechaza) y confirmar que la sesión queda activa antes de
      T-0 — evitar hacerlo por primera vez en vivo frente al jurado.
- [ ] `GET /config/acciones` (con `X-API-Key`) → **reconfirmar en vivo, no asumir el valor de esta
      lista** (no se pudo verificar contra la API real al escribir esta revisión, 2026-08-13, con
      la API caída — ver `puntos_criticos_demo.md`). El valor esperado documentado hasta ahora es
      `{"bajo":"alertar","medio":"notificar_admin","alto":"terminar_procesos","critico":"terminar_y_denegar"}`,
      pero ese `medio:notificar_admin` es el mapeo *viejo*, previo al cambio a `notif_niveles` (ver
      nota de más abajo) — hoy podría estar en cualquier valor y ya no importa para que dispare el
      mail. Este mapeo sigue importando solo para que la acción de enforcement mostrada en
      `/alertas` sea la esperada. Si difiere de lo que se quiere mostrar, corregir con
      `PUT /config/acciones` antes de seguir.
- [ ] `GET /config/notificaciones` → confirmar `emails_admin` incluye al menos la dirección del
      autor (verificada en `sesiones_16.md`: `fedemunta@gmail.com`). Ya no hay restricción de
      destinatario único (Gmail SMTP, ver `sesiones_16.md`) — puede tener más de una dirección.
- [ ] En la misma respuesta de `GET /config/notificaciones`, confirmar `notif_niveles` =
      `{"bajo":false,"medio":true,"alto":false,"critico":false}` — es lo que efectivamente dispara
      la escena 6 al pasar por `medio` (agregado en `parte_a_historial_y_parte_b_notif_independiente.md`,
      independiente de `/config/acciones`). Si difiere, corregir con `PUT /config/notificaciones`.
- [ ] Confirmar que `api/.env` tiene `SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM`
      cargados (necesarios solo si se va a intentar el envío real de `notificar_admin` en vivo,
      ver escena 6). Sin esas variables, `notificar_admin` sigue funcionando pero solo loguea, no
      rompe nada — pero entonces no hay envío real que mostrar.
- [ ] Umbrales en default (`bajo` 0-40, `medio` 40-70, `alto` 70-90, `critico` 90-100) — si un
      ensayo previo los tocó, restaurar con `PUT /config/umbrales`.

## 2. Guion escena por escena

### Escena 1 — Arranque limpio

**Hacer:** pasos de la checklist previa ya cubren esto (API arriba, `/health` en `real`, mapeo
confirmado, carpeta vacía).

**Esperar:** `GET /health` responde 200 con `redis_modo=real`.

**Si falla:** ver troubleshooting §2.4.

### Escena 2 — Arrancar el agente

**Hacer:**
```
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement
```

**Esperar:** log `Agente PEP activo. uid=demo-pfi ... dry_run=True`, seguido de un evento
`login_successful` con score inicial (típico 15-60, nivel `bajo`/`medio`).

**Tiempo:** instantáneo.

**Si falla:** confirmar que la API ya está arriba (el agente no reintenta conexión indefinidamente
en todas sus rutas) y que no hay otro proceso del agente corriendo contra el mismo `uid`.

**Nunca** correr sin `--dry-run-enforcement` en la demo en vivo — el enforcement real ya quedó
validado y grabado (`guion_demo_50porciento_1.md`, sección "Mitigación real"), no se repite frente
al jurado sin autorización puntual explícita.

### Escena 3 — Disparar el escenario de exfiltración

**Hacer:**
```
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7
```

**Esperar:** ~25-30s de ejecución (14 ciclos, pausa 1.2s + overhead de proceso). Salida sin error,
exit 0.

**Tiempo:** ~30s de comando + tiempo de exposición en pantalla del dashboard mientras corre.

**Si falla:** revisar que `C:\PFI_DEMO\confidencial` no tenga permisos denegados de una corrida
anterior sin `--revert` (ver troubleshooting §2.5).

### Escena 4 — Dashboard en vivo

**Hacer:** mostrar `/` (listado, columna Acción) y `/alertas` mientras corre la escena 3, o
inmediatamente después.

**Esperar:** score subiendo, nivel escalando. Resultado típico según la tabla vigente de 6 corridas
(2026-08-08, `guion_demo_50porciento_1.md`): **6/6 cae en `alto`** (score ~88-90), 0/6 en `medio`
como nivel final, 0/6 en `crítico` — `alto` es el caso base a presentar, no una posibilidad entre
otras. Todas pasan por `medio` de forma transitoria en el camino (dispara `notificar_admin`
orgánicamente), así que la escena 6 igual se cubre. Columna "Acción" poblada
(`terminar_procesos` en las 6 corridas recientes; `terminar_y_denegar` si escala a `crítico`,
no observado en esta muestra).

**Bonus opcional (sin preparación):** abrir `/usuarios/demo-pfi` y mostrar "Eventos recientes" con
el campo `detalle` (nombre de proceso/archivo) poblado en vivo mientras el score escala — ya
confirmado en el dry-run (`sesiones_9.md`).

### Escena 5 — RF-11, evidencia de respaldo

**Hacer:** mencionar RF-11, mostrar el log de la corrida real (con enforcement real, no
`--dry-run-enforcement`) documentada en `guion_demo_50porciento_1.md` sección "Mitigación real".

**No repetir en vivo** — es enforcement real (mata proceso, aplica ACL real) y ya está grabado como
evidencia.

### Escena 6 — notificación por nivel (agregado de esta entrega)

Ya no es un paso aparte: con `notif_niveles.medio=true` confirmado en el checklist previo, el
email se dispara orgánicamente al pasar por `medio` en tránsito hacia `alto` (nivel final típico
de la corrida, ver tabla vigente de 6 corridas en `guion_demo_50porciento_1.md`) — no hace falta
invocar nada a mano ni correr un script aparte.

**Importante (cambio de esta sesión):** el disparo depende de `notif_niveles[nivel_sugerido]`,
NO de qué `accion_id` esté mapeado a ese nivel en `/config/acciones`. Antes de este cambio,
`medio → notificar_admin` en `/config/acciones` era lo único que lo activaba; ahora esa acción
podría ser cualquier otra (`alertar`, etc.) y el mail se dispararía igual, siempre que
`notif_niveles.medio` esté en `true`. `notificar_admin` sigue existiendo como acción de
enforcement seleccionable, pero ya no tiene ningún efecto especial sobre el mail.

**Hacer:** mientras corre la Escena 4 (dashboard en vivo), mencionar que cada transición a un
nivel con `notif_niveles[nivel]=true` dispara un intento de email vía SMTP (Gmail, desde
`sesiones_16.md`), resuelto enteramente del lado de la API, no-op para el agente — y que hay un
cooldown de 10 minutos por uid (`NOTIF_COOLDOWN_SEC`, `api/app/scoring/notifications.py`) para no
mandar un mail por cada evento mientras el uid se queda sostenido en ese nivel: se espera como
mucho un email por corrida de demo. El mail trae uid, nivel, score, timestamp, narrativa (Gemini o
fallback mecánico), una sección "Qué hacer ahora" y el apéndice de eventos considerados.

**Esperar:** log `notificar_admin: email enviado a <emails_admin> (uid=demo-pfi)` una sola vez
durante la corrida. Eventos subsiguientes en `medio` deberían loguear `notificar_admin: omitido
por cooldown activo` en vez de mandar otro mail — visible si se sigue el log de la API en vivo.

**Si no llega a tiempo o falla:** no reintentar en vivo frente al jurado — mostrar como evidencia
de respaldo el log y el mail transcripto en `sesiones_16.md`, y aclarar verbalmente que el
mecanismo ya está verificado en sesiones previas, y que el disparo orgánico en vivo es una
demostración adicional, no la única prueba de que funciona.

**Tiempo:** sin tiempo dedicado — corre en paralelo a la Escena 4.

### Escena 7 — Historial (opcional)

**Hacer:** si se quiere mostrar historial, forzar cierre de día con un evento con fecha del día
siguiente, revisar `/historial`.

**Esperar:** entrada persistida en Postgres visible en `/historial`.

Sigue como paso **opcional** — no se promovió a fijo en esta entrega (decisión del autor,
2026-08-08).

## 3. Secuencia de cierre/reset entre ensayos

Correr esto entre cada ensayo completo, y al final del día:

1. Detener el agente (Ctrl+C o matar el proceso).
2. `python -m agent.main --revert` — restaura ACL de `C:\PFI_DEMO\confidencial` y limpia
   `country_override.txt`/`islocalip_override.txt`. Si se probó `suspender_proceso` en algún
   ensayo (no aprobado para esta entrega, pero por si se ensayó aparte), este mismo comando
   también llama `resume_suspended_processes()`.
3. `POST /usuarios/demo-pfi/reset` — limpia estado vivo en Redis para ese uid. Recordar: esto
   **no** revierte configuración global (umbrales, mapeo, notificaciones) — son estados separados.
4. `DELETE /usuarios/{uid}` para cualquier uid de prueba adicional usado en el ensayo (ej.
   `ensayo-pep` si se corrió `ensayo_demo_pep.py` aparte). **Actualizado (el gap de
   `sesiones_11.md` ya fue corregido en `sesiones_19.md`): tanto `DELETE` como `POST .../reset`
   sí limpian `scoring:{uid}:notif_cooldown`** — `delete_usuario()` y `reset_usuario()`
   (`api/app/scoring/routes.py`) llaman `delete_notif_cooldown(uid)` explícitamente. Si se quiere
   forzar un segundo email en un reensayo inmediato durante la demo, `DELETE /usuarios/{uid}` (o
   `POST /usuarios/{uid}/reset`) ya alcanza — no hace falta esperar los 10 minutos del cooldown.
5. Si se tocaron umbrales o mapeo de acciones durante el ensayo (ej. para forzar un nivel
   distinto y probar algo), volver a los valores de demo con `PUT /config/umbrales` /
   `PUT /config/acciones` antes del próximo ensayo o de la demo real.
6. Confirmar `C:\PFI_DEMO\confidencial` vacía otra vez.

## 4. Troubleshooting puntual

### 2.4 — `api/.env` shadowing (histórico, ya resuelto — verificar que sigue resuelto)

Bug histórico: `api/.env` (con placeholders SMTP, sin `REDIS_URL`/`SUPABASE_DB_URL`) le ganaba al
`.env` de raíz si la API se arrancaba con `cd api && uvicorn ...`, dejando la API en
`redis_modo=fake`/`postgres_configurado=false`. **Corregido en código** en `sesiones_8.md` (carga
explícita del `.env` de raíz por path absoluto, sin `override=True`; `api/.env` solo aporta
`SMTP_*`). Confirmado que sigue resuelto en el dry-run de `sesiones_9.md` (2026-08-08), arrancando
exactamente con el comando estándar `cd api && uvicorn ...`.

Si pese a esto `GET /health` sale con `redis_modo=fake` el día de la demo: no es este bug (ya está
en código, no en el `.env`) — revisar más bien si `.env` de raíz tiene las credenciales de Upstash
reales cargadas, o si hay un problema de red genuino. Plan B: `SCORING_FAKE_REDIS=1`.

### 2.5 — Carpeta `confidencial` con acceso denegado de una corrida anterior

Si una corrida previa terminó con `terminar_y_denegar` real (no dry-run) sin correr `--revert`
después, la ACL real puede seguir denegando acceso incluso al propio agente. Correr
`python -m agent.main --revert` antes de intentar nada más sobre esa carpeta.

### SMTP Gmail

Migrado de Mailtrap a Gmail SMTP en `sesiones_16.md` (App Password de 16 caracteres, no la
contraseña normal de la cuenta). Límites de envío altos, sin la restricción de destinatario único
que tenía Mailtrap en modo test — sigue siendo best-effort: si `SMTP_PASSWORD` falta o es inválido,
`notificar_admin` sigue siendo una acción válida, solo loguea y no rompe `POST /eventos`.

## 5. Qué NO hacer en vivo

- **No correr el agente sin `--dry-run-enforcement`** durante la presentación frente al jurado.
  Motivo: mata procesos reales y aplica ACL real sobre `C:\PFI_DEMO` — ya validado y grabado como
  evidencia, repetirlo en vivo es riesgo sin beneficio adicional.
- **No agregar una dirección del jurado a `emails_admin` sin confirmar antes que Gmail la entrega**
  (verificar en una prueba previa, no en vivo) — evitar una pausa incómoda frente al jurado
  esperando un mail que podría caer en spam o demorarse.
- **No prometer `nivel=crítico` como resultado garantizado** antes de correr el escenario —
  0/6 en la muestra más reciente (2026-08-08). `alto` sí es el resultado típico a esta fecha
  (6/6 en `guion_demo_50porciento_1.md`), pero hay variabilidad documentada (Debouncer + ruido
  de apps reales) — no descartar del todo que una corrida caiga en `medio` si el jurado insiste
  en una garantía absoluta.
- **No ensayar `suspender_proceso` en vivo frente al jurado.** Motivo: no fue aprobado para esta
  entrega (decisión del autor, 2026-08-08) — queda fuera del guion, aunque esté implementado y
  verificado.
- **No dejar el mapeo de acciones o los umbrales tocados** después de un ensayo sin restaurarlos
  antes de la demo real. Motivo: un valor de prueba olvidado puede cambiar qué acción se muestra
  en la columna "Acción" frente al jurado, de forma inconsistente con lo ensayado.
