# Cloud-Native UEBA Security System

## Project Objective
A Cloud-Native security system that calculates a Dynamic Confidence Score for users based on behavioral logs from the CLUE-LDS dataset. The system detects anomalies (e.g., Account Hijacking, Impossible Travel) using Machine Learning and provides real-time risk mitigation in a Zero Trust Architecture.

## Architecture Structure
This repository is structured as a Monorepo containing the following components:
- `/agent`: local endpoint agent acting as **Policy Enforcement Point (PEP)**: collects OS
  signals, sends them to the scoring API and executes real mitigation actions on the machine.
  Runs on the host, not in a container. See "Agente PEP" below.
- `/api`: FastAPI Central Orchestrator managing Risk Scores, PostgreSQL, Redis state, and Security configurations.
- `/ml_core`: Machine Learning Logic for session reconstruction, feature engineering, and Isolation Forest training.
- `/frontend`: React + Tailwind dashboard for Risk Visualization and alert management (Fase 8).
- `/data`: Local storage ignored by git (contains `raw/` and `processed/` data).

## Setup Instructions

### 1. Infrastructure (Database & Cache)
Use Docker Compose to spin up the PostgreSQL database and Redis cache:
```bash
docker-compose up -d db redis
```

### 2. API (FastAPI Orchestrator)
Navigate to the `api` directory:
```bash
cd api
python -m venv .venv
# On Windows: .\.venv\Scripts\activate
# On Unix: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.scoring.main:app --reload --port 8001
```
> The former Supabase/JWT ingest app (`app.main`) is archived under `legacy/`
> and is not part of the final scope. See `legacy/README.md`.

### 3. Agent (Policy Enforcement Point)
```bash
pip install -r agent/requirements.txt
```
The agent runs on the host as a normal user — **do not run it elevated**, the actions it
performs do not require it. See "Agente PEP" below for the demo procedure.

### 4. ML Core
Navigate to the `ml_core` directory:
```bash
cd ml_core
python -m venv .venv
# Activate environment...
pip install -r requirements.txt
```

### 5. Dashboard (Frontend)
The dashboard consumes the standalone Fase 7 scoring API (`app.scoring`, port
`8001`), not the main `api/app/main.py` app (port 8000, requires Supabase
credentials). Start the scoring API first:
```bash
cd api
uvicorn app.scoring.main:app --reload --port 8001
```
Then, in another terminal, set up and run the frontend:
```bash
cd frontend
cp .env.example .env   # set VITE_API_URL if the API isn't on localhost:8001
npm install
npm run dev
```

---

## Agente PEP

El agente de `agent/` cierra el ciclo PDP→PEP: recolecta señales locales, las envía a la API
de scoring (que decide) y ejecuta la mitigación en la máquina (que cumple). El disparo se
decide por `nivel_sugerido`, no por un score numérico, así que cambiar los umbrales desde el
dashboard modifica el comportamiento del agente en caliente.

| Nivel | Acción local |
|---|---|
| `bajo` / `medio` | ninguna |
| `alto` | termina los procesos de la allowlist local |
| `critico` | además deniega el acceso a la carpeta protegida (`icacls`) |

Las señales del sistema operativo se traducen al vocabulario de 44 tipos con el que se entrenó
el modelo (CLUE-LDS); la tabla de mapeo está en el docstring de `agent/collectors.py`.

### Restricciones de seguridad del diseño

- La API **nunca** indica qué proceso terminar: sólo devuelve un nivel. El objetivo lo elige el
  agente desde su allowlist local. El canal es HTTP plano sin firma de respuesta, así que sin
  esta separación quien suplantara a la API obtendría ejecución arbitraria en el endpoint.
- El match de procesos es por marcador de línea de comandos, nunca por nombre de intérprete.
- La denegación sólo se aplica a rutas dentro de `agent.config.DEMO_ROOT` y sólo después de
  guardar el ACL previo.
- **Limitación conocida**: `POST /eventos` exige el tier admin, la misma key que habilita
  `POST /usuarios/{uid}/reset`. Un tier propio del agente queda fuera del alcance de la PoC.

### Demo en vivo

> Antes de correr la demo, leer [`DEMO.md`](DEMO.md): lista qué partes del guion son
> configuración de demostración y cuáles son comportamiento real del sistema.

Preparación:
```bash
docker-compose up -d redis
cd api && uvicorn app.scoring.main:app --reload --port 8001   # otra terminal
cd frontend && npm run dev                                    # otra terminal
mkdir C:\PFI_DEMO\confidencial
```

**La demo no depende de la hora real de ejecución.** `--hora-simulada 11` hace que el agente
selle cada evento con las 11:00 hora argentina — igual que `--vpn RU` declara un país de salida
simulado. Es un valor declarado, nunca el default: sin el flag se usa la hora real y el agente
sólo lo activa con un log `WARNING` explícito. Con override, la curva
`bajo → alto → critico` es la misma a cualquier hora del día.

Ensayo previo (opcional, ya no hay que calibrar horario):

```bash
python scripts/ensayo_demo_pep.py                # guion de la demo, tal como se hara
python scripts/ensayo_demo_pep.py --hora-art 16  # simula correrlo a las 16: mismo resultado
python scripts/ensayo_demo_pep.py --sin-override # fallback: como seria con la hora real
```

No toca la máquina ni necesita Redis (usa el stand-in en memoria). Con `--hora-simulada 11`
(default) la curva es siempre: calentamiento `bajo`, `alto` en el evento #28, `critico` en el #41.

**Fallback sin override** (`--sin-override`, o el agente sin `--hora-simulada`): el score vuelve
a depender de `avg_hour` y `off_hours_ratio` del agregado diario, y la curva medida es

| Hora local | Calentamiento | Fase exfiltración | Con país simulado |
|---|---|---|---|
| 09:00 | `bajo` (6.5) | no pasa de `medio` | `critico` (98.3) |
| 11:00 | `bajo` (17-24) | `alto` en el evento #28 | `critico` (98.6) |
| 16:00 | ya arranca en `alto` (76) | `alto` | `critico` (99.1) |
| 19:00 | ya arranca en `critico` | `critico` | `critico` |

es decir, la ventana utilizable sería 10:00-13:00. Es exactamente la dependencia que el override
elimina.

Guion:
```bash
# 1. estado fresco
curl -X POST -H "X-API-Key: $SCORING_ADMIN_KEY" http://localhost:8001/usuarios/demo-pfi/reset

# 2. arrancar el agente (usuario normal, sin elevacion)
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11

# 3. actividad normal: editar un par de archivos en C:\PFI_DEMO\confidencial -> nivel 'bajo'

# 4. escenario de riesgo -> sube a 'alto' y el agente TERMINA este proceso en vivo
python scripts/demo_exfil.py

# 5. relanzar con pais simulado -> 'critico', el agente DENIEGA la carpeta
python scripts/demo_exfil.py --vpn RU
```

### Cierre del día (para que la corrida aparezca en el historial)

`historial_scores` sólo se escribe cuando el día calendario **cierra**, es decir cuando llega el
primer evento de otra fecha UTC. Una demo del mismo día no deja fila y la pestaña de historial
del dashboard no muestra la corrida. Para forzar el cierre, después del paso 5 y **con el agente
ya detenido** (Ctrl+C; si sigue corriendo, sus eventos cierran también el día sintético y dejan
una segunda fila con la fecha de mañana):

```bash
# reemplazar <manana> por la fecha UTC siguiente (YYYY-MM-DD)
curl -X POST -H "X-API-Key: $SCORING_ADMIN_KEY" -H "Content-Type: application/json" \
  http://localhost:8001/eventos \
  -d '{"id":1,"time":"<manana>T12:00:00Z","uid":"demo-pfi","uidType":"name",
       "type":"logout_occured","params":{},"location":{"countryCode":"AR"},
       "role":null,"isLocalIP":true}'
```

El día de la demo queda persistido en Postgres con su score final y se ve en la pestaña de
historial. El `reset` del paso de reversión limpia el estado residual de ese evento de cierre.

Mantener el total por debajo de 50 eventos: a partir de ahí se completa un chunk LSTM, la
cobertura pasa a `completa` y el score deja de ser IsoForest puro. El ensayo avisa si se cruza.

**Presupuesto de eventos en la máquina real** (medido en la corrida de punta a punta): el
`ProcessCollector` reporta *todo* proceso que arranca o termina en el equipo, no sólo los de la
demo. Con la máquina en reposo son ~5-10 eventos/minuto; con aplicaciones abriéndose de fondo
(Docker Desktop arrancando, navegador, terminales) el guion cruza los 50 eventos antes de la
fase de país simulado, la cobertura pasa a `completa` y el score final baja de ~97 (`critico`) a
~73 (`alto`): el escalón de denegación de carpeta no llega a dispararse. Para la defensa:

- cerrar las aplicaciones de fondo antes de arrancar el agente;
- usar `--ciclos 2` o `--ciclos 3` en `demo_exfil.py` (los 5 por defecto sólo entran si la
  máquina está realmente quieta);
- verificar en el log del agente que la cobertura sigue siendo `parcial` al llegar al país
  simulado.

Con ese presupuesto la corrida real da `bajo` (~20) → `medio` (~48) → `critico` (~97). El
escalón `alto` intermedio es transitorio: el cambio de país mueve el score de ~48 a ~97 en un
solo evento. Si se quiere mostrarlo como paso propio, bajar el umbral de `alto` desde
`ThresholdsConfigPage` antes de la fase de exfiltración — el PDP es configurable en caliente y
el agente responde al `nivel_sugerido`, no al número.

Nota: el primer evento del día sale `medio` (~58) porque un agregado diario de un solo evento
es atípico para el modelo; baja a `bajo` a partir del segundo.

### Reversión (dejar la máquina como estaba)

**Detener el agente primero** (Ctrl+C). El PEP verifica la denegación contra la máquina y no
sólo en memoria, así que si sigue corriendo vuelve a aplicar la política mientras el uid siga en
`critico` — es el comportamiento correcto, pero pelea contra la reversión:

- revertir con el agente vivo y el uid todavía en `critico` → lo vuelve a denegar en el evento
  siguiente;
- resetear con el agente vivo y el país simulado todavía activo → el día nuevo acumula `RU` y
  después `AR`, dos países en el mismo día vuelven a dar `critico`, y deniega de nuevo.

```bash
# 1. Ctrl+C en la terminal del agente
# 2. restaurar la ACL y limpiar el pais simulado
python -m agent.main --revert
# 3. limpiar el estado del uid
curl -X POST -H "X-API-Key: $SCORING_ADMIN_KEY" http://localhost:8001/usuarios/demo-pfi/reset
```
Verificar abriendo `C:\PFI_DEMO\confidencial`. El historial en Postgres no se borra con el
reset, por diseño: la corrida queda registrada para mostrarla en la pestaña de historial.

Con esta secuencia la demo se repite sin pasos manuales extra: relanzar el agente (paso 2 del
guion) y volver a empezar. **Resetear siempre antes de relanzarlo**: si arranca con el uid en
`critico`, deniega la carpeta en su primer evento.

Para ensayar sin tocar la máquina: `python -m agent.main --dry-run-enforcement`.

---

> [!CAUTION]
> ## Security Warning
> **NEVER commit `.bin`, `.key`, or `.env` files.**
> This repository uses hashed UIDs and HMAC-SHA256 signatures to protect identity and data integrity.
> The cryptographic keys and salts required for these operations are located inside `api/security/keys/` and are strictly ignored by `.gitignore`.
> If you are setting up this project for the first time, coordinate with your team to securely obtain these credentials via your secrets manager.
