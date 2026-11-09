# Ensayos de la demo del video 3

## 0. Diseño offline (motor real, Redis en memoria)

Antes de tocar AWS se corrió el pipeline real de la API in-process (`SCORING_FAKE_REDIS=1`,
`SCORING_TERCER_MODELO=iso`, sin Postgres ni SMTP) con distintos estados iniciales y secuencias de ataque. Lo que
decidió el diseño:

| Variante | Resultado |
|---|---|
| Historia con días de 10 eventos / 6 tipos | Los días históricos dan **alto** (75-78): el ISO entrenado en CLUE ve raro un día de host "completo". Se pasó a días de 5 eventos / 4 tipos → 27-34, bajo |
| Lucía arranca el día solo con el login del agente | Primer evento 45 (**medio**) con un día de 1 evento → se siembra la mañana de hoy (4 eventos) y arranca en ~19 |
| Exfiltración sin cambio de país | Máximo ~57 (medio). No alcanza alto |
| Historia reciente (último día ayer, o hace 1-8 días) | Sin crítico: el decaimiento (vida media 3 d) deja el peso de hoy en 0,21-0,85 |
| Historia de 5 días, sin proceso auxiliar en el ciclo | Crítico un solo evento (90,4) y vuelve a alto/medio: el baseline personal absorbe el día (sin anomalía ISO no se congela) |
| **12 días de hace 38-52, proceso auxiliar por ciclo, otro país desde el ciclo 2** | Crítico en el 1.º-2.º evento desde el otro país, 91,8-93,4; con ruido de fondo aleatorio (6 semillas, 40 % de eventos extra) crítico en todas, ≥ 92,7 |

## Ensayos contra AWS

Release `20261108-175917-5c36b9d` (ISO + novedad), EC2 t3.medium us-east-2, agente en esta PC (`FEDE-PC`, Windows 10)
apuntado a `https://3-147-149-208.sslip.io/api`. Cada ensayo es `demo\ensayo_completo.ps1`, que sigue la línea de
tiempo del guion: trabajo normal a las 0:25, ataque a las 1:05 (t = 66 s), reversión a las 3:50 y fin a las 4:15.
Entre ensayos, `demo\reset_toma.ps1` (~4 min). Tiempos en segundos **desde que se lanza el ataque**.

| # | Hora (ART) | Duración total | Nivel tras trabajo normal | medio | alto | crítico (score) | Agente confirma `terminar_y_denegar` | Ventana del ataque cerrada | Carpeta denegada | Sesión Keycloak cerrada | Reversión | Resultado |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 22:05 | 4:16 | bajo | — | 32,8 (84,5) | 40,3 (93,8) | 49,1 | sí | sí | nivel `critico` escrito (sin sesión abierta: no se medía todavía) | sí | **OK** |
| 2 | 22:19 | 4:16 | bajo | 21,4 (43,3) | — (*) | 33,8 (90,4) | 46,3 | sí | sí | **sí** (1 → 0) | sí | **OK** |
| 3 | 22:29 | 4:15 | bajo | — | 33,8 (89,5) | 38,8 (91,6) | 48,8 | sí | sí | **sí** (1 → 0) | sí | **OK** |

(*) En el ensayo 2 pasó de medio a crítico sin detenerse en alto; el alto apareció después del crítico (65 s, 89,4),
cuando los eventos que siguen llegando bajan el puntaje.

**Duración:** 4:15-4:16 en los tres (la línea de tiempo es fija; lo que se mide es que cada salto entre en su tramo). El
crítico cae entre 1:40 y 1:46 del video (t = 66 s + 33,8 a 40,3 s), y la ventana del ataque desaparece entre 1:52 y 1:55: dentro del tramo
1:40-1:55 del guion. Margen hasta el máximo de 4:30: 14 s.

**Latencia de punta a punta medida:** el agente espera ~3-4 s por evento (`POST /eventos` contra la EC2, Upstash y
Supabase en el camino); el evento crítico tarda ~6-8 s porque arma el correo dentro del request (Gemini + SMTP ~3 s,
`notificar_admin: ... email enviado` en el log). Desde que el panel muestra crítico hasta que el agente confirma la
acción: 8,8 / 12,5 / 10,0 s. El evento de prueba del checklist (`verificar.ps1`) tardó 3,9 s.

**Correo:** enviado en los tres ensayos (log de la API: `narrativa generada con Gemini modelo=gemini-3.1-flash-lite`,
`email enviado a ssantiagomociulsky@gmail.com, fedemunta@gmail.com`). La llegada a la bandeja no se verificó desde
acá: revisarla en el ensayo con navegador.

## Hallazgos (para el informe, sin cambiar código)

1. **Decaimiento vs. crítico en el día:** con un último día cerrado ayer, el peso del día en curso es
   `1 - 0,5^(1/3) = 0,206`; con el ancla en ~30, el puntaje provisional no pasa de ~45 aunque el día sea el más raro
   posible. Un usuario activo todos los días que es comprometido hoy no llega a crítico (ni a `terminar_y_denegar`)
   en el día, salvo por la regla de piso, que lo deja en alto. La demo usa una historia de hace 38-52 días para que
   se vea la respuesta automática; vale la pena decirlo en la defensa si preguntan.
2. **La regla de piso no se dispara** con eventos de host en esta release: el percentil poblacional del ISO del día
   del ataque queda en ~98, debajo del corte de anomalía (p99). Coincide con "ISO CLUE fuera de dominio en host".
3. **El baseline personal absorbe el ataque** mientras el ISO no lo marca anómalo (no se congela): con historia corta
   el crítico dura un evento y el puntaje cae.
4. **`icacls /restore` da error 1300** en esta PC y el agente cae a `/remove:d` (funciona, pero quita todas las
   denegaciones del usuario en el árbol). Ya estaba contemplado en el código; queda registrado.
5. **Config de AWS desalineada** con lo documentado: alto en 60 y correo apagado. `preparar_estado.ps1` lo deja en el
   default (40/70/90, correo solo en crítico).

## Para la próxima toma

- Los tres ensayos se corrieron con la PC en uso y con procesos de fondo (terminal de desarrollo incluida): todos esos
  procesos entraron como eventos de Lucía (`node.exe`, `bash.exe`, `SearchFilterHost.exe`) y el resultado se sostuvo.
  En la grabación, con menos ruido, la expectativa es la misma (el ensayo offline con ruido aleatorio también llegó).
- El margen del crítico es chico (90,4 a 93,8 contra el umbral de 90). Si en una toma el 2.º evento desde el otro
  país queda en 89, el ciclo siguiente lo cruza (offline: 91-94 durante todo el ciclo 2-3).
- Falta el ensayo con navegador (dashboard + Keycloak con OTP + Gmail a la vista) que solo pueden hacer los
  narradores. Y el Plan B local no se ensayó.
