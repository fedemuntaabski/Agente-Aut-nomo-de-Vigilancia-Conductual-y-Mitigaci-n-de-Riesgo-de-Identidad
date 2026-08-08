# Manual operativo de demo — entrega 18/08/2026

Runbook del día. No reemplaza `docs/general/guion_demo_50porciento_1.md` (que sigue siendo la
referencia de contenido, talking points y tabla de corridas) — este documento es la secuencia
de comandos/acciones a ejecutar, en orden, con qué esperar y qué hacer si algo no sale.

Escenario base: el guion original (escalamiento de score, columna Acción en `/alertas`, mención
RF-11 por video). Único agregado aprobado para esta entrega: **notificar_admin**, mostrado con
evidencia ya verificada + intento de envío real en vivo (ambas opciones, aprobado explícitamente
por el autor el 2026-08-08 — ver `sesiones_9.md`).

Confirmado en dry-run del 2026-08-08 (`sesiones_9.md`): el guion corre punta a punta sin roces.
Este manual documenta ese flujo ya validado.

## 1. Checklist previo (T-30 min)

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
- [ ] `GET /config/acciones` (con `X-API-Key`) → confirmar mapeo vigente:
      `{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}`.
      Si difiere, corregir con `PUT /config/acciones` antes de seguir — no asumir que quedó
      igual que la última sesión.
- [ ] `GET /config/notificaciones` → confirmar `email_admin` = dirección de la cuenta Mailtrap del
      autor (verificada en `sesiones_6.md`: `fedemunta@gmail.com`). Si es otra, decidir antes de
      la demo si se deja o se vuelve a esa (Mailtrap solo entrega a la dirección de la cuenta).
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

**Esperar:** score subiendo, nivel escalando. Resultado típico según la tabla de 5 corridas de
`guion_demo_50porciento_1.md`: **4/5 cae en `medio`, 1/5 en `alto`**, 0/5 en `crítico` — no prometer
`alto` como resultado garantizado si el jurado pregunta antes de correr. Columna "Acción" poblada
(`alertar`, `terminar_procesos` o `terminar_y_denegar` según nivel alcanzado y mapeo vigente).

**Bonus opcional (sin preparación):** abrir `/usuarios/demo-pfi` y mostrar "Eventos recientes" con
el campo `detalle` (nombre de proceso/archivo) poblado en vivo mientras el score escala — ya
confirmado en el dry-run (`sesiones_9.md`).

### Escena 5 — RF-11, evidencia de respaldo

**Hacer:** mencionar RF-11, mostrar el log de la corrida real (con enforcement real, no
`--dry-run-enforcement`) documentada en `guion_demo_50porciento_1.md` sección "Mitigación real".

**No repetir en vivo** — es enforcement real (mata proceso, aplica ACL real) y ya está grabado como
evidencia.

### Escena 6 — notificar_admin (agregado de esta entrega)

Dos partes, en este orden — mostrar evidencia primero, después intentar el envío real:

**Parte A — evidencia ya verificada (sin efecto real, siempre mostrar esto):**

Mostrar `/umbrales` con la config de notificaciones (`email_admin` = `fedemunta@gmail.com`) y
explicar el flujo: `critico` → `notificar_admin` → email vía SMTP (Mailtrap), resuelto entero del
lado de la API, no-op para el agente. Mostrar como evidencia el log de `sesiones_6.md`:
```
app.scoring.notifications: notificar_admin: email enviado a fedemunta@gmail.com (uid=verif-notificar-admin-mailtrap)
```
Aclarar la restricción: sin dominio propio verificado en Mailtrap, el envío solo entrega a la
dirección de la cuenta (`fedemunta@gmail.com`), no a un mail del jurado.

**Parte B — intento de envío real en vivo (efecto real, depende de red/Mailtrap):**

Reusa el mismo mecanismo de disparo directo ya verificado en `sesiones_6.md` (no es un endpoint
nuevo ni lógica nueva — llamada directa a funciones ya existentes en `api/app/scoring/`):
```python
from app.scoring.config_store import set_email_admin
from app.scoring.notifications import notificar_admin_si_corresponde

set_email_admin("fedemunta@gmail.com")
notificar_admin_si_corresponde("demo-notificar-admin", "critico", 95.5)
```
Correr esto como script puntual (`python -c "..."` o un `.py` de un uso) desde el venv de raíz,
con la API arriba (para que tome la config ya cargada) o directamente contra el proceso en marcha.

**Esperar:** log `notificar_admin: email enviado a fedemunta@gmail.com (uid=demo-notificar-admin)`
sin excepciones.

**Si falla o no llega a tiempo:** no reintentar en vivo frente al jurado — caer de vuelta en la
Parte A (evidencia ya mostrada) y seguir. Aclarar verbalmente que el mecanismo ya está verificado
con éxito en una sesión previa (`sesiones_6.md`), y que el intento en vivo es una demostración
adicional, no la única prueba de que funciona.

**Tiempo:** 1-2 min total (A+B).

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
   `demo-notificar-admin` de la escena 6, `ensayo-pep` si se corrió `ensayo_demo_pep.py` aparte).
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

### Restricción Mailtrap (si se usa la Parte B de la escena 6)

Sin dominio propio verificado en Mailtrap Sending (modo test), el remitente queda forzado a
`demomailtrap.co` y el destinatario queda restringido a la dirección con la que se creó la cuenta
Mailtrap (`fedemunta@gmail.com`). No intentar cambiar `email_admin` a un mail del jurado esperando
que llegue — no va a entregar.

## 5. Qué NO hacer en vivo

- **No correr el agente sin `--dry-run-enforcement`** durante la presentación frente al jurado.
  Motivo: mata procesos reales y aplica ACL real sobre `C:\PFI_DEMO` — ya validado y grabado como
  evidencia, repetirlo en vivo es riesgo sin beneficio adicional.
- **No cambiar `email_admin` a una dirección ajena** (del jurado, de un evaluador) esperando que
  el mail llegue. Motivo: restricción de Mailtrap sin dominio verificado — no va a entregar, y
  genera una pausa incómoda frente al jurado esperando un mail que no va a llegar.
- **No prometer `nivel=alto` o `crítico` como resultado garantizado** antes de correr el
  escenario. Motivo: variabilidad documentada (Debouncer + ruido de apps reales) — la corrida
  típica de hoy cae en `medio` (4/5), no en `alto`.
- **No ensayar `suspender_proceso` en vivo frente al jurado.** Motivo: no fue aprobado para esta
  entrega (decisión del autor, 2026-08-08) — queda fuera del guion, aunque esté implementado y
  verificado.
- **No dejar el mapeo de acciones o los umbrales tocados** después de un ensayo sin restaurarlos
  antes de la demo real. Motivo: un valor de prueba olvidado puede cambiar qué acción se muestra
  en la columna "Acción" frente al jurado, de forma inconsistente con lo ensayado.
