# Demo del video 3 — UMBRAL contra AWS

**Para grabar, empezar por [`PASO_A_PASO.md`](PASO_A_PASO.md)** (hoja única para imprimir).

Runbook para grabar la demo de 4:15 (máximo 4:30) contra la EC2 (`us-east-2`, release `20261116-103416-4e85d1d`,
Isolation Forest sin país + regla de ubicación + novedad informativa; el crítico del ataque con VPN sale de la regla
de ubicación, con motivo visible en el panel). Los ensayos de `ensayos.md` son de la release anterior (IF con país). Guion con tiempos y frases: [`guion_demo.md`](guion_demo.md). Resultados de los
ensayos: [`ensayos.md`](ensayos.md).

**Qué se ve:** Lucía Fernández (Administración, PyME ficticia) trabaja normal → alguien con su sesión empaqueta y
"envía" archivos de `Sueldos 2026` saliendo por otro país → el puntaje pasa a crítico en ~35-40 s → el agente cierra
la ventana del ataque y bloquea la carpeta, Keycloak cierra la sesión de Lucía y llega un correo al administrador →
"Por qué pasó esto" → reversión y la carpeta vuelve.

Nada de esto cambia el producto: los scripts de esta carpeta son clientes de la API (siembran eventos con keys de
agente, ajustan config runtime por los endpoints existentes) o envuelven al agente tal como es. Datos, nombres y
archivos son ficticios.

## Scripts (desde la raíz del repo, en PowerShell)

| Script | Qué hace | Tiempo |
|---|---|---|
| `.\demo\preparar_estado.ps1` | Config al default (umbrales 40/70/90, crítico = `terminar_y_denegar`, correo solo en crítico), carpetas en `C:\Empresa`, saca de la lista los uids viejos, siembra a Lucía y 6 compañeros en **bajo**, Lucía en Keycloak, keys de agente | ~4,5 min |
| `.\demo\iniciar_agente.ps1` | Agente (PEP) de Lucía apuntado a AWS. **En su propia ventana**, dejarla abierta | — |
| `.\demo\verificar.ps1` | Checklist: health, evento de prueba de punta a punta, config, panel en bajo, agente, carpeta, Keycloak. `-Latido` renueva el "sin reportar"; `-MostrarPassword` muestra la contraseña de Lucía en Keycloak | ~40 s |
| `.\demo\atacar.ps1` | El "ataque" simulado y benigno en una ventana nueva ("Copiando archivos - Sueldos 2026") | ~40 s hasta crítico |
| `.\demo\revertir.ps1` | `python -m agent.main --revert` y comprueba que la carpeta vuelve | ~2 s |
| `.\demo\reset_toma.ps1` | Para repetir: detiene el agente, revierte, re-siembra a Lucía, limpia Keycloak, latido a los compañeros | ~4 min |
| `.\demo\monitor.ps1` | Cronómetro de solo lectura (ventana fuera de cuadro): cada cambio de nivel con segundos desde el ataque | — |
| `.\demo\ensayo_completo.ps1` | Ensayo automático con la línea de tiempo del guion; escribe `demo\registros\ensayos.csv` | 4:16 |

Todos son idempotentes y terminan con `[ERROR]` y código 1 si algo falla. `demo\registros\` (logs del agente, CSV) no
se versiona.

## Checklist previo a grabar

1. **Prender la EC2** (≥ 10 min antes): `.\infra\deploy\prender.ps1` → tiene que decir `/health/ready por HTTPS: 200`.
   Anotar la URL del dashboard (`https://<ip-con-guiones>.sslip.io`). **La API local tiene que estar apagada**
   (comparte Redis y Supabase).
2. **Estado inicial:** `.\demo\preparar_estado.ps1` → termina en `Todo en bajo`.
3. **Agente:** abrir una ventana de PowerShell nueva → `.\demo\iniciar_agente.ps1`. Esperar la línea
   `login_successful -> ... nivel=bajo`.
4. **Verificación (incluye un evento de prueba de punta a punta):** `.\demo\verificar.ps1 -MostrarPassword` →
   `Todo listo para grabar`.
5. **Abrir ventanas** (layout abajo):
   - Navegador 1: dashboard, logueado como admin, en la lista de usuarios.
   - Navegador 2 (pestaña): `https://<host>/auth/realms/ueba-demo/account` logueado como `lucia.fernandez`
     (contraseña del paso 4). Así hay una sesión real que el sistema va a cerrar.
   - Pestaña de Gmail del administrador (llega a las casillas de administrador configuradas en el panel).
   - Explorador de archivos en `C:\Empresa\Administracion` (se ven `Proveedores` y `Sueldos 2026`).
   - Consola de PowerShell en la raíz del repo, lista para `.\demo\atacar.ps1` y después `.\demo\revertir.ps1`.
   - (Fuera de cuadro) `.\demo\monitor.ps1` y la ventana del agente.
6. **Grabar dentro de los 15 min** desde el paso 2 (después el panel marca a los compañeros "sin reportar"; si hace
   falta, `.\demo\verificar.ps1 -Latido`). No abrir ni cerrar programas que no estén en el guion: cada proceso es un
   evento de Lucía (en los ensayos entraron hasta los procesos de la terminal que los corría). Cerrar antes
   herramientas que lancen procesos solas (asistentes, actualizadores, IDE).
7. **Repetir la toma:** `.\demo\reset_toma.ps1` → volver al paso 3. Entre tomas, cerrar sesión de Lucía en Keycloak
   no hace falta (el reset la cierra); volver a loguearla en el navegador 2.
8. **Al terminar (siempre):** cerrar la ventana del agente, `.\demo\revertir.ps1` si quedó la carpeta bloqueada,
   `.\infra\deploy\apagar.ps1` → `Confirmado: la instancia está stopped`, y `.\infra\deploy\revisar_gastos.ps1` →
   `[VERDE]`.

## Layout para grabar (OBS, 1920×1080)

```
+-------------------------------+-------------------------------+
|  Navegador: dashboard          |  Escritorio de Windows        |
|  (960x1080, zoom 90 %)         |  arriba: Explorador en        |
|  lista -> detalle de Lucia ->  |  C:\Empresa\Administracion    |
|  "Por que paso esto"           |  abajo: consola (atacar /     |
|                                |  revertir) y la ventana del   |
|                                |  "ataque" cuando aparece      |
+-------------------------------+-------------------------------+
```

- Dos escenas de OBS: **"Lado a lado"** (captura de la ventana del navegador a la izquierda + captura de pantalla
  recortada a la derecha) y **"Navegador completo"** para "Por qué pasó esto", Keycloak y Gmail (2:40-3:45).
- Monitor secundario fuera de cuadro: `monitor.ps1` y la ventana del agente (los narradores ven los tiempos ahí).
- Fuente de la consola ≥ 18 pt; esconder la barra de tareas y las notificaciones de Windows (modo Concentración).

## Por qué este estado (lo que hay que saber para explicarlo)

- **Historia de Lucía:** 12 días de trabajo normal (5 eventos por día: login, Bloc de notas, guarda `Pagos
  noviembre.csv` en Proveedores, navegador), **de hace 38 a 52 días**, más la mañana de hoy (9-10:20). Motivos,
  medidos en el ensayo offline (`ensayos.md` §0):
  - *Decaimiento* (vida media 3 días): el score de hoy se mezcla con el último día cerrado con peso
    `1 - 0,5^(días/3)`. Con actividad **ayer** el peso de hoy es 0,21 y **el crítico es inalcanzable en el día**
    (el máximo posible ronda 28 + 0,79 × el ancla). Con el último día hace 38, el peso es 0,9998. Esto es una
    propiedad del producto, no de la demo: un usuario activo todos los días comprometido hoy llega a alto/medio el
    primer día y a crítico recién si la anomalía se sostiene. Queda anotado en `ensayos.md` como hallazgo.
  - *Novedad:* el cuantil poblacional de "recursos nuevos por día" mira 30 días; los días sembrados quedan afuera
    y no lo contaminan. En AWS está en *cold start* (menos de 50 muestras), así que la novedad no sube el nivel:
    aparece solo en la explicación ("primer acceso a …").
  - *Baseline personal:* 60 muestras históricas hacen que el día del ataque se aleje lo suficiente de lo habitual.
- **Aprendizaje:** Lucía tiene 64 eventos antes de empezar (umbral de aprendizaje en AWS: 21), así que la acción no se
  ablanda.
- **Lo que lleva a crítico:** el ataque arranca local (medio, a veces) y en el ciclo 2 la sesión sale por otro país
  (`country_override.txt`, la simulación de VPN declarada en `DEMO.md`). Dos países en el mismo día es la señal más
  fuerte del Isolation Forest (feature set v1, `n_distinct_countries`). Sin ese cambio, la exfiltración sola queda en
  medio (~57): no alcanza para alto.
- **Regla de piso:** en estas tomas **no se activa**. El percentil poblacional del Isolation Forest queda en ~98, por
  debajo de su corte de anomalía (p99), y la novedad no escala por cold start. El nivel sale del puntaje calibrado.
  No contarla en la narración.
- **Después del crítico** el agente sigue mandando eventos (fin del proceso del ataque, procesos de fondo) y el
  puntaje baja a ~89 (alto) a los ~25 s. Es real: el sistema sigue marcando riesgo alto hasta que alguien lo revisa.
- **Config de AWS que se encontró cambiada** y `preparar_estado.ps1` vuelve al default documentado: el umbral de
  alto estaba en 60 (default 70) y el correo estaba apagado en los cuatro niveles; quedó solo en crítico.
- **Keys de agente:** en la EC2 (`SCORING_STRICT_AUTH=1`) `POST /eventos` no acepta la admin key. Cada uid del elenco
  tiene su key, dada de alta con `scripts/manage_agent_key.py alta <agent_id> --uid <uid>` (mecanismo existente) y
  guardada en Parameter Store como `/pfi-ueba/DEMO_AGENT_KEYS` (SecureString, JSON uid → key). Para revocarlas:
  `python scripts/manage_agent_key.py revocar <agent_id>` por cada agent_id de `python demo/sembrar.py elenco` y
  `aws ssm delete-parameter --name /pfi-ueba/DEMO_AGENT_KEYS --profile pfi --region us-east-2`.
- **Marcador del proceso:** el agente termina procesos cuya línea de comandos contiene `demo_exfil` (su default); por
  eso el script del ataque se llama `demo_exfil_sueldos.ps1` y `atacar.ps1` lo lanza armando el nombre por partes
  (si la consola que lo lanza contuviera el marcador, también la cerraría).
- **Reversión:** `icacls /restore` falla en esta PC (error 1300, privilegio faltante) y el agente usa su respaldo
  `/remove:d`, que quita las denegaciones del usuario en `C:\Empresa\Administracion`. Resultado correcto en todos los
  ensayos (la carpeta vuelve a abrir). En `C:\Empresa` no hay otras denegaciones que perder.

## Integraciones: qué se muestra y qué no

| Integración | Estado en la EC2 | En la demo |
|---|---|---|
| Correo al administrador (Gmail SMTP) con texto de Gemini | Funciona: `notificar_admin: narrativa generada con Gemini` + `email enviado` en el log de la API, ~3 s dentro del evento crítico | **Sí** (crítico; cooldown 10 min por usuario: el reset lo limpia) |
| Keycloak: cierre de sesión en crítico | Funciona: en los ensayos 2 y 3 la sesión abierta de Lucía pasó de 1 a 0 y `ueba_risk_level=critico` | **Sí** (recargar la pestaña de cuenta → pide login) |
| Keycloak: pedido de código (OTP) en el siguiente login | Flujo `browser-ueba` del realm (alto/crítico ⇒ OTP), validado el 2026-10-14 (`iam_keycloak/README.md`). **No re-verificado con navegador en esta sesión** | Mostrarlo solo si aparece en el ensayo con navegador previo a grabar; si no, cortar en la pantalla de login |
| "Por qué pasó esto" (resumen, evolución, señales, acción) | Endpoint y página existentes; alimentados por el mismo estado que se ve en los ensayos | **Sí** |
| Auditoría | La página `/auditoria` es de cambios de **configuración** (muestra el cambio de umbrales que hizo `preparar_estado.ps1`), no de eventos | Opcional; la confirmación del agente se ve en el detalle de Lucía (`terminar_y_denegar` ejecutado) |
| Novedad al nivel | Cold start en AWS (< 50 muestras de 30 días) | Solo como señal en la explicación |

## Plan B: API local (si AWS falla durante la grabación)

Mismo modelo, mismos scripts. Con la EC2 apagada (comparten Redis y Supabase):

```powershell
# Terminal 1 - API local con el MISMO camino que la EC2 (el .env local trae SCORING_TERCER_MODELO=markov)
$env:SCORING_TERCER_MODELO = 'iso'      # la variable de entorno gana sobre el .env (load_dotenv no pisa)
cd api; ..\.venv\Scripts\uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001
# Comprobar en el log que NO diga "markov" al cargar artefactos, y que GET /config/umbrales sea 40/70/90.

# Terminal 2 - frontend
cd frontend; npm run dev

# Terminal 3 - estado, agente y demo (Keycloak y Parameter Store de keys se saltean solos en local,
#              salvo la key del agente, que se sigue leyendo de Parameter Store)
.\demo\preparar_estado.ps1 -ApiUrlLocal http://127.0.0.1:8001
.\demo\iniciar_agente.ps1 -ApiUrlLocal http://127.0.0.1:8001     # en su ventana
.\demo\verificar.ps1 -ApiUrlLocal http://127.0.0.1:8001
.\demo\atacar.ps1 ; .\demo\revertir.ps1 ; .\demo\reset_toma.ps1 -ApiUrlLocal http://127.0.0.1:8001
```

En local no hay Keycloak (ese tramo se corta) y la latencia es de decenas de ms: el crítico llega antes (dejar la
narración igual, el ataque tiene sus propias pausas). El correo sale si `api/.env` tiene `SMTP_*`.
**Plan B no ensayado en esta sesión** (solo AWS); probarlo una vez antes del día de grabación.
