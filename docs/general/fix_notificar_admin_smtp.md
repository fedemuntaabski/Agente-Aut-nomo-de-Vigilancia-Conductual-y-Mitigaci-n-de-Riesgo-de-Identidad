# Fix notificar_admin — diagnóstico SMTP Gmail real (2026-08-10)

## Contexto

Sesión previa (`docs/general/plan_testing_funcional_inyector.md`, 2026-08-09)
registró **0/122** envíos reales exitosos de `notificar_admin` — Gmail rechazó
las credenciales configuradas en `api/.env`:

```
(535, b'5.7.8 Username and Password not accepted. For more information, go to
5.7.8  https://support.google.com/mail/?p=BadCredentials ...')
```

El autor recargó manualmente `SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM` en
`api/.env` después de esa sesión, pero nadie había confirmado desde entonces
si Gmail aceptaba las credenciales nuevas — no había habido un smoke test
real (`docs/general/exploratorio_notif_y_monitoreo.md`, 2026-08-10, lo dejó
como recomendación pendiente). Esta sesión corrió ese smoke test.

## 1. Diagnóstico de configuración (estático)

- `api/.env`: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`,
  `SMTP_USER=fedemunta@gmail.com`, `SMTP_FROM=fedemunta@gmail.com`.
  `SMTP_PASSWORD`: 16 caracteres, sin comillas, sin espacios internos ni al
  borde (formato correcto de un Gmail App Password).
- `.env` de raíz no define ninguna key `SMTP_*` — sin riesgo de shadowing.
- Loader (`api/app/scoring/main.py:25-30`) usa `dotenv_values()` (parser real
  de python-dotenv) para copiar solo `SMTP_*`/`GEMINI_*` de `api/.env` — sin
  riesgo de truncar espacios internos aunque los hubiera.
- Conclusión de esta fase: no se encontró ningún bug de formato/parsing en
  `api/.env` ni en el loader. Si el envío real fallaba, no era por eso.

## 2. Diagnóstico SMTP crudo

Script standalone (`smtplib` puro + `set_debuglevel(1)`, fuera del repo, no
commiteado, sin llamar a `send_message`/`sendmail`), reusando las
credenciales reales de `api/.env` vía `dotenv_values()`. Secuencia:
EHLO → STARTTLS → EHLO → LOGIN.

**Resultado: `AUTH OK`.**

```
password_len=16 password_suffix=...jg
RESULT: AUTH OK (STARTTLS+LOGIN accepted)
```

Transcripción SMTP (redactada — las líneas `send:` del intercambio `AUTH`
se reemplazan por placeholder, nunca se muestra el payload base64 de
credenciales):

```
send: 'ehlo [...]'
reply: 250-smtp.gmail.com at your service...
send: [REDACTED n=12 bytes]                    # STARTTLS
reply: 220 2.0.0 Ready to start TLS
send: 'ehlo [...]'
reply: 250-... AUTH LOGIN PLAIN XOAUTH2 ...
send: [REDACTED n=67 bytes]                     # AUTH LOGIN + user/pass
reply: 235 2.7.0 Accepted
send: [REDACTED n=8 bytes]                      # QUIT
reply: 221 2.0.0 closing connection ...
```

`235 2.7.0 Accepted` — Gmail aceptó las credenciales actuales. El App
Password rotado por el autor después de la sesión del 08-09 funciona. No se
tocó `notifications.py` — no hacía falta, no era un bug de código.

## 3. Test E2E (API real)

- `GET /health`: `redis_ok=true`, `redis_modo=real`, `postgres_ok=true`,
  `artefactos_cargados=true` — pegando contra Redis/Postgres reales.
- `GET /config/acciones`: `{"bajo":"alertar","medio":"notificar_admin","alto":"terminar_procesos","critico":"terminar_y_denegar"}`
  — sin drift respecto a la sesión previa, no hizo falta override.
- `GET /config/notificaciones`: `{"emails_admin":["fedemunta@gmail.com"]}`
  — sin cambios.
- Disparo: `DELETE /usuarios/digital-harlequin-possum-procuratorfiscal`
  (404, ya limpio) + `python scripts/simulator.py --uid sin-lstm --api-url
  http://localhost:8001 --api-key <admin>` — réplica real (no dry-run) de 24
  eventos históricos. Primer `nivel=medio` en el evento
  `2020-11-19T14:53:47Z` (score≈57.9); eventos `medio` posteriores quedaron
  suprimidos por el cooldown de 600s, como se espera.
- Log del servidor:
  ```
  notificar_admin: narrativa generada con Gemini modelo=gemini-3.1-flash-lite
  notificar_admin: usando narrativa de Gemini (uid=digital-harlequin-possum-procuratorfiscal)
  notificar_admin: email enviado a fedemunta@gmail.com (uid=digital-harlequin-possum-procuratorfiscal)
  notificar_admin: omitido por cooldown activo (uid=digital-harlequin-possum-procuratorfiscal)   # x3
  ```
  Un solo intento de envío real en toda la sesión, sin excepción, con
  narrativa de Gemini (no fallback mecánico).
- Cleanup: `DELETE /usuarios/digital-harlequin-possum-procuratorfiscal` → 204.
  Proceso uvicorn de prueba bajado. No hizo falta revertir ningún override de
  `acciones`/`umbrales` (no se aplicó ninguno).

## Estado final

**CORREGIDO EN CÓDIGO, PENDIENTE CONFIRMACIÓN DEL AUTOR**

No se tocó código — la causa raíz de la falla previa era credencial (App
Password viejo/inválido), no un bug de `notifications.py`. La rotación
manual del autor resolvió el 535. SMTP acepta las credenciales, el servidor
real intentó el envío sin excepción.

**Esto no alcanza para marcar "resuelto"**: un `235 Accepted` o un log
"email enviado" no prueban entrega real (precedente: `sesiones_15.md`,
Mailtrap aceptó con `250 Ok` y el mail nunca llegó a destino). Falta que el
autor confirme, revisando `fedemunta@gmail.com` (incluyendo spam/
promociones), si llegó el mail con asunto:

```
[UEBA] digital-harlequin-possum-procuratorfiscal nivel=medio score=57.89227123274887
```

## Archivos tocados

Ninguno. No se encontró bug de código — la causa era credencial/cuenta, ya
resuelta por la rotación manual del autor. Único artefacto de esta sesión es
este documento.
