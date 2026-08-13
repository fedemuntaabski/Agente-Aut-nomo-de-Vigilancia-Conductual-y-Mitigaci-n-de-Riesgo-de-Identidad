# Puntos críticos para la demo del 50% (2026-08-18)

Anexo a `guion_demo_50porciento_1.md` y `manual_demo_18082026.md`. Este documento no repite los
pasos operativos de esos dos — es lectura previa para el autor: qué preguntas es probable que
haga el jurado, cómo responderlas sin inventar nada que el código no respalde, y qué verificar
antes del día.

## A. Decisiones de alcance que pueden generar preguntas del jurado (y cómo responder)

**RF-02 — HTTP sin TLS entre agente↔API y frontend↔API.**
Es una decisión de alcance documentada, no un descuido. Justificación: priorizar el
funcionamiento completo de CU-01/CU-02 en el tiempo disponible; TLS quedó pospuesto sin fecha
porque cambia la capa de transporte central del sistema sin necesidad funcional para la demo.

**RNF-06 — reversibilidad parcial.**
`terminar_procesos` no es reversible por naturaleza del sistema operativo (un proceso terminado
no se puede "revivir"). Hay un bug conocido en `agent/main.py --revert` (da exit 0 aunque
`icacls /remove:d` falle) — **no mostrar ese comando en vivo**. Si preguntan, explicar la
limitación técnica real, no prometer una reversibilidad que no existe.

**RF-13 — parcial.**
El catálogo de acciones por nivel de riesgo tiene 4 niveles fijos (bajo/medio/alto/crítico); la
UI no permite crear reglas nuevas más allá de esos 4 niveles.

**Cold-start / regla_piso.**
Un usuario nuevo puede recibir un score alto (incluso "crítico") en su primer evento. Es
comportamiento esperado del sistema actual (no hay baseline personal por usuario todavía — se
compara contra la población de entrenamiento), mitigado parcialmente por el modo "usuario nuevo"
(si esa rama ya está mergeada a la fecha de la demo, confirmar). La solución de fondo (baseline
personal) es CU-04, fuera de alcance del 50%.

**Docker roto.**
No se usa en la demo, todo corre local. Aclarar que es una decisión de alcance conocida, no algo
que se esconde.

**`historial_scores` vacío para el uid de demo.**
Comportamiento esperado, no bug — el día calendario de ese uid nunca cerró (no llegó un evento
con fecha distinta). Si la Escena 7 (historial, opcional) entra en la demo, tenerlo explicado de
antemano.

**`notif_niveles` desacoplado de `accion_id`.**
El mail de notificación ahora depende de niveles configurables (bajo/medio/alto/crítico), no de
qué acción se ejecutó — por eso puede llegar un mail con acción "alertar" y no llegar con
"terminar_procesos", según cómo esté configurado.

## B. Cosas ya resueltas que hay que tener frescas (para no dudar en vivo)

- Login activado y sincronizado en toda la documentación viva (`guion_demo_50porciento_1.md`,
  `manual_demo_18082026.md` — agregado en esta revisión, ver resumen abajo).
- Auditoría de seguimiento más reciente: 14 RF implementados + 1 parcial (RF-13) del alcance de
  CU-01/CU-02, sin regresiones.
- `notificar_admin` resuelto de punta a punta (Gmail SMTP real + narrativa por Gemini).

## C. Si preguntan por el modelo de IA (aunque el trabajo de fondo es post-50%)

- Scoring híbrido: Isolation Forest (agregado diario, 8 features) + LSTM Autoencoder (por evento,
  buffers de 50), combinados con `w_iso=0.5` cuando hay cobertura completa. Decaimiento temporal
  con vida media de 3 días.
- Aclarar honestamente que no hay baseline personal por usuario todavía — es la mejora principal
  planeada para después del 50%.

## Resumen de verificación (Paso 1, 2026-08-13)

Verificado en vivo contra el repo actual, no contra memoria de sesiones anteriores.

**Confirmado / sin cambios:**
- Puerto 8001 es correcto y consistente en todo el código activo (`api/app/scoring/main.py`,
  `agent/config.py`, Dockerfile, README). No había nada escuchando al momento de escribir esto —
  normal, la API no estaba levantada, no es una config rota.
- `.venv` de raíz poblado: `numpy==1.26.4`, `tensorflow==2.16.1`, `psycopg2-binary==2.9.9`.
- No existe video/captura de respaldo de RF-11 en el repo — consistente con lo que el propio
  guion ya documenta (el video viejo es anterior a RF-11); el respaldo real es el log de la
  corrida con enforcement real, ya documentado en `guion_demo_50porciento_1.md`.
- `LANL_DATA_PATH` solo aparece en código muerto (`legacy/app/config.py`) y correctamente
  señalado como config muerta en `docs/api/arquitectura_api.md:761`. No contamina documentación
  viva de demo.

**Cambió respecto a lo documentado antes / se agregó en esta revisión:**
- **Login (`admin`/`admin`) faltaba como paso explícito en ambos documentos de demo — agregado**
  (`guion_demo_50porciento_1.md`, `manual_demo_18082026.md`).
- **El levantamiento del frontend (`npm run dev`) nunca estuvo documentado como paso — agregado**
  en ambos documentos. Sin este paso, ni el login ni la Escena 4 ("mostrar el dashboard") tenían
  con qué ejecutarse.
- El checklist de `manual_demo_18082026.md` para `GET /config/acciones` pedía confirmar un
  mapeo (`medio:notificar_admin`) que corresponde al mecanismo *viejo* de disparo de mail, ya
  reemplazado por `notif_niveles`. Se agregó una advertencia explícita para no confundirlo con lo
  que hoy dispara el mail.

**Sin confirmar — verificar antes del 18/08:**
- **`GET /config/acciones` en Redis real.** La API no estaba corriendo al momento de esta
  revisión (puerto 8001 sin respuesta), así que no se pudo hacer el `GET` en vivo. El default de
  *código* (`api/app/scoring/config_store.py`) es
  `{bajo:alertar, medio:alertar, alto:terminar_procesos, critico:terminar_y_denegar}`, pero eso
  no dice nada sobre qué hay hoy en Redis runtime — reconfirmar con la API arriba antes de la
  demo, siguiendo el checklist ya actualizado en `manual_demo_18082026.md`.
- **Seguridad — `api/.env.example` con secretos reales commiteados.** `SMTP_PASSWORD` (App
  Password de Gmail) y `GEMINI_API_KEY` están en texto plano en un archivo trackeado en git desde
  hace varios commits, a diferencia del `.env.example` de raíz que sí usa placeholders. El repo
  tiene remoto en GitHub; no se pudo confirmar con certeza si es público o privado. **Acción
  recomendada, fuera del alcance de este documento pero urgente:** rotar el App Password de Gmail
  y la clave de Gemini, y reemplazar el contenido de `api/.env.example` por placeholders — antes
  del 18/08, independientemente de si el repo es público.
- **`docs/api/arquitectura_api.md` desactualizado.** Sigue describiendo el disparo de mail como
  atado a `accion_id=="notificar_admin"` + `notif_cooldown`, sin ninguna mención a `notif_niveles`
  (el mecanismo real vigente, ya documentado en
  `docs/general/parte_a_historial_y_parte_b_notif_independiente.md` y en los dos documentos de
  demo). No bloqueante para la demo en sí, pero conviene actualizarlo para que no quede como
  referencia contradictoria si el jurado lo revisa.
