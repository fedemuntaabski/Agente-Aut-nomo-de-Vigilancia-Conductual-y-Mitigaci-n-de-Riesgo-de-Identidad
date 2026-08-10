# Sesión 18 — Diagnóstico "Connection refused" agente → API (8001 vs 8000)

Objetivo de la sesión: investigar por qué `agent/` reportaba `Connection refused`
contra `localhost:8001` al correr `python -m agent.main --dry-run-enforcement`. Pedido
original del autor: confirmar que el agente estaba mal configurado (apuntando a 8001
cuando la API "real" corría en 8000, según el `.env` de raíz) y corregirlo.

## 1. Investigación (solo lectura)

- `agent/config.py:25` — `DEFAULT_API_URL = "http://localhost:8001"`. Hardcodeado, no
  lee ninguna env var para `api_url`. Único override posible: flag CLI `--api-url`
  (`agent/main.py:82`, propagado en `agent/main.py:121` y usado en `agent/main.py:210`
  para construir el `ScoringClient`). `agent/api_client.py` no define URL propia —
  `post_event()` arma `f"{self.api_url}/eventos"` con lo que le pasan.
- El puerto real documentado y usado por la API (`api/app/scoring/main.py`, el
  entrypoint verdadero) es **8001** en todos lados: docstring de arranque, `docker_config/
  Dockerfile.api:10` (`CMD [..., "--port", "8001"]`), `docker_config/docker-compose.yml:9`
  (mapeo `8001:8001`), y consistente en `README.md`, `docs/agente/*`, `docs/api/*`,
  `docs/frontend/*`, etc.
- `API_PORT` (root `.env`) **no lo lee** `api/app/scoring/main.py` — solo lo consume
  `legacy/app/config.py`, código muerto confirmado (ver `CLAUDE.md`, sección
  "Restricciones y limitaciones conocidas"). El `.env` de raíz con `API_PORT=8000`/
  `API_URL=http://localhost:8000/` era inerte: no manejaba nada del flujo real, había
  quedado desactualizado respecto al puerto real (8001).
- `frontend/.env` ya apuntaba correctamente a `VITE_API_URL=http://localhost:8001/`,
  reforzando que 8001 es la convención vigente, no 8000.
- Confirmado con el autor (pregunta directa durante la sesión): la API corre en 8001.

Conclusión: **diagnóstico invertido respecto al pedido original**. `agent/config.py` no
tenía el bug — ya apuntaba al puerto correcto. El `Connection refused` reportado era
operativo (la API no estaba escuchando en 8001 en el momento del intento, no un
mismatch de configuración entre agente y API).

## 2. Qué se cambió

- `.env` (raíz), líneas 18-19: `API_PORT=8000` → `API_PORT=8001`,
  `API_URL=http://localhost:8000/` → `API_URL=http://localhost:8001/`. Alinea el valor
  con el puerto real, elimina la fuente de esta confusión a futuro. No es una constante
  de negocio (no aplica la regla de evidencia empírica de `CLAUDE.md` — es config de
  proceso, no `w_iso`/`vida_media_dias`/umbrales).
- **Nada tocado en `agent/` ni en `api/`** — ningún archivo de código de ninguno de los
  dos lados (PEP/PDP) se modificó. No aplica ningún invariante sobre contrato de
  evento, modelo o lógica de negocio.

## 3. Verificación pendiente (a cargo del autor)

Lectura de código no alcanza para cerrar el caso — falta correr en vivo:

```
# Terminal 1 — levantar la API real en 8001
cd api
uvicorn app.scoring.main:app --reload --port 8001

# Terminal 2 — agente en modo dry-run (usa el default 8001, ya correcto, sin --api-url)
python -m agent.main --dry-run-enforcement
```

Confirmar que ya no aparece `Connection refused` y que el `POST /eventos` llega. Si
sigue fallando con la API efectivamente arriba en 8001, el problema es otro (firewall,
proceso no escuchando en esa interfaz, etc.) — no config de puerto.

No hay test automatizado que cubra esto: `scripts/run_regression_test.py` compara score
offline vs online, no conectividad agente↔API.
