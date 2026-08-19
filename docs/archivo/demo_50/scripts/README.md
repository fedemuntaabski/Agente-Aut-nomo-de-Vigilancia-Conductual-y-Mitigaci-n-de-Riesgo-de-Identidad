# Scripts de la demo — referencia, no copia

> **Archivado 2026-08-19** — la demo del 18/08/2026 ya ocurrió; esta carpeta queda como
> registro histórico.

Ninguno de estos scripts vive físicamente en `demo_50/`. Todos dependen de
`REPO_DIR = Path(__file__).resolve().parent.parent` y de `agent/`/`api/` como
hermanos directos de `scripts/` — moverlos rompe esos imports (ver
`auditoria_demo_50.md`, sección 1). Se listan acá con el comando exacto de
invocación; correr siempre desde la **raíz del repo**.

Entorno: usar `.venv-api` (tiene numpy/tensorflow en versiones compatibles) y,
si falta, instalar `httpx==0.25.1` (pin de `scripts/requirements.txt` — una
versión más nueva rompe `TestClient` contra el `starlette` pineado en
`api/requirements.txt`).

## Caso malo — exfiltración, alto riesgo (existentes)

```
python scripts/ensayo_demo_pep.py                 # rehearsal in-process, seguro, sin tocar la maquina
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7   # EN VIVO, requiere agente corriendo, efectos reales
```

## Caso bueno — usuario normal, bajo riesgo (nuevo, cubre gap 1)

```
python scripts/caso_bajo_riesgo.py                 # jornada normal, hora 11 ART, se mantiene bajo/medio
python scripts/caso_bajo_riesgo.py --hora-simulada 16 --eventos 40
```

Corrida in-process, mismo mecanismo que `ensayo_demo_pep.py` (`TestClient`,
`SCORING_FAKE_REDIS=1`). Pensado para correr justo antes o después del guion
de alto riesgo, mismo formato de tabla, para que el contraste sea directo.

## Catálogo completo de acciones (nuevo, cubre gap 2)

```
python scripts/catalogo_acciones.py
python scripts/catalogo_acciones.py --hora-simulada 16
```

Reconfigura temporalmente el mapeo nivel→accion_id vía `PUT /config/acciones`
en 2 pasadas para mostrar las 6 acciones del catálogo (`alertar`,
`suspender_proceso`, `terminar_procesos`, `denegar_carpeta`,
`notificar_admin`, `terminar_y_denegar`), y restaura el mapeo original al
terminar. In-process, no ejecuta ninguna acción real sobre la máquina.

## Regresión / soporte (existentes, no forman parte de la narrativa de la demo)

```
python scripts/run_regression_test.py    # unico test automatizado del repo
python scripts/simulator.py --uid completa --dry-run
python scripts/simulate_day_pass.py --uid <uid> --start-date 2026-08-01 --days 5 --dry-run
python scripts/ensayo_concurrencia_redis.py   # requiere Redis real, SCORING_FAKE_REDIS=0
```
