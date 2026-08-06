# Hallazgos y changelog de sesión — scripts/ y flujo end-to-end de demo, serie 2

Auditoría de estado real (2026-08-06), read-only sobre código. `arquitectura_scripts.md`,
`hallazgos_scripts_1.md` y `DEMO.md` se trataron como pista a verificar, no como fuente de verdad.
Este documento no repite el inventario completo de `scripts/` (ya cubierto y vigente en
`arquitectura_scripts.md`) — se enfoca en lo que pidió esta auditoría: argumentos reales de los
scripts de demo/ensayo, si necesitan el agente corriendo para tener efecto, el diagrama de
conexión completo de un ensayo de demo, y el procedimiento de reset confirmado contra código real.

## 1. Scripts de escenario de demo — argumentos reales

### `scripts/demo_exfil.py` (`build_parser()`, líneas 66-76)

```
--carpeta          Path, default DEFAULT_WATCH_DIR (= C:/PFI_DEMO/confidencial, agent/config.py:20)
--ciclos           int, default 5
--pausa            float, default 1.5   # segundos entre operaciones
--vpn               str, default None    # código de país a simular (ej. RU)
--vpn-desde-ciclo  int, default 1        # ciclo desde el cual se activa el país simulado
```

Confirmado por lectura del código, no del docstring: **no llama a la API en ningún momento** — no
hay `import requests`/`httpx`, ni sockets, en todo el archivo. Sus únicos efectos reales son:
- `write_text`/`rename`/`unlink` sobre `--carpeta` (crea, modifica, renombra, borra archivos) —
  esto es lo único que el `FileSystemCollector` del agente puede ver.
- Spawnea un proceso auxiliar corto (`subprocess.run([...python -c "sleep"...])`) para generar
  señal de `app_enabled`/`app_disabled`.
- Si `--vpn` está seteado, escribe `country_override.txt` (y, desde el fix RF-01,
  `islocalip_override.txt` con `"false"`) dentro de `DEMO_ROOT` — los mismos archivos que lee el
  agente, nunca la API directamente.

**Conclusión: `demo_exfil.py` no tiene ningún efecto sobre el score si `agent/main.py` no está
corriendo en paralelo.** Es un generador de actividad pasivo: alguien tiene que estar mirando la
carpeta para que la actividad se traduzca en eventos.

### `scripts/ensayo_demo_pep.py` (`build_parser()`, líneas 87-102)

```
--hora-art           int, default None
--hora-simulada      int, default HORA_SIMULADA_DEMO
--sin-override       store_true
--ciclos-exfil       int, default 5
--ciclos-vpn         int, default 1
--pais               str, default "AR"
--pais-vpn           str, default "RU"
```

A diferencia de `demo_exfil.py`, este **sí llama a la API directamente**, in-process, vía
`TestClient(app)` de FastAPI (`.post("/eventos", ...)` en el propio script) — no necesita ni el
agente ni un servidor `uvicorn` levantado. Usa `SCORING_FAKE_REDIS=1`. Es el ensayo recomendado
para validar el guion de demo sin tocar la máquina (`DEMO.md:110-127`).

### `scripts/run_regression_test.py`

**No usa `argparse` en absoluto** — confirmado por ausencia de `import argparse` y de cualquier
`ArgumentParser` en el archivo. Se corre sin flags: `python scripts/run_regression_test.py`. Config
(paths, tolerancias, uid objetivo) hardcodeada como constantes de módulo. También llama la API
in-process vía `TestClient`, mismo patrón que `ensayo_demo_pep.py` — no necesita agente ni servidor
corriendo.

### `scripts/ensayo_concurrencia_redis.py` (bonus, adyacente a regresión)

```
--n        int, default 30   # eventos concurrentes a disparar
--uid      str, default "concurrencia-test"
--workers  int, default 15
```

Este sí requiere una API real levantada (dispara requests HTTP concurrentes de verdad, no usa
`TestClient`) — usado en `docs/api/dependencias_upstash_supabase.md` §0.6 para verificar el fix de
contención en `redis_state.update_state()`.

## 2. Diagrama de flujo — un ensayo de demo real, componente por componente

```
Terminal 1 (cd api)        Terminal 2 (raíz repo)         Terminal 3 (raíz repo)      Terminal 4 (cd frontend)
┌────────────────┐         ┌──────────────────────┐        ┌────────────────────┐     ┌──────────────────┐
│ uvicorn         │◄────────│ python -m agent.main │        │ demo_exfil.py       │     │ npm run dev       │
│ app.scoring.    │  POST   │ (loop de polling,    │  toca  │ crea/modifica/borra │     │ (Vite, :5173)     │
│ main:app        │ /eventos│ 1s por default)       │archivos│ archivos en         │     │                   │
│ :8001           │────────►│ FileSystemCollector/  │◄───────│ C:/PFI_DEMO/        │     │                   │
│                 │ verdict │ ProcessCollector/     │        │ confidencial        │     │                   │
│ IsoForest+LSTM  │────────►│ AppAccessCollector/   │        │                     │     │                   │
│ →nivel_sugerido │         │ NetworkCollector      │        └────────────────────┘     └──────────────────┘
│ →accion_id      │         │        │                                                          ▲
│                 │         │        ▼ si nivel amerita                                          │
│ Redis:          │         │ enforcement local        GET /usuarios, /health, etc.              │
│ scoring:{uid}   │         │ (icacls / terminar        cada 7s ─────────────────────────────────┘
│                 │         │  procesos)
└────────────────┘         └──────────────────────┘
```

Orden real de arranque (`DEMO.md:52-69,97-108`, confirmado contra código):

1. **Terminal 1** — API: `cd api && uvicorn app.scoring.main:app --reload --port 8001`.
2. Verificar que `C:\PFI_DEMO\confidencial` existe (o setear `AGENT_AUTO_CREATE_DEMO_DIR=1`).
3. **Terminal 2** — Agente, **desde la raíz del repo**:
   `python -m agent.main --uid demo-pfi --country AR --hora-simulada 11`.
4. **Terminal 3** — Generador de actividad, desde la raíz del repo:
   `python scripts/demo_exfil.py` (o `--vpn RU` para simular salida por otro país).
5. **Terminal 4** — Frontend: `cd frontend && npm run dev`, para ver la curva reflejarse en vivo.
6. (Opcional) Forzar cierre de día con un `POST /eventos` de fecha futura si se quiere mostrar la
   pestaña "Con historial".

> ⚠ DISCREPANCIA — `docs/scripts/hallazgos_scripts_1.md` §4 ("Secuencia para levantar todo en un
> clon limpio") documenta el arranque del agente como:
> ```
> python agent/main.py
> ```
> **Este comando no funciona.** `agent/main.py:40-58` usa imports absolutos de paquete
> (`from agent import collectors`, `from agent.api_client import ScoringClient`, etc.). Al correr
> `python agent/main.py` como script directo (no como módulo), Python agrega al `sys.path` el
> directorio del propio script (`.../agent/`), no la raíz del repo — no existe ningún paquete
> `agent` visible desde ahí, así que el import falla con
> `ModuleNotFoundError: No module named 'agent'`. El comando correcto, confirmado por el propio
> docstring de `agent/main.py:12-16` y por `DEMO.md:58`, es:
> ```
> python -m agent.main
> ```
> corrido desde la raíz del repo. `hallazgos_scripts_1.md` es del 2026-08-03 (antes de que
> `agent/__init__.py` se agregara como marcador de paquete, o simplemente un error de transcripción
> nunca ejercitado) — no se corrigió en esta pasada porque es un documento de registro histórico,
> pero vale la pena señalarlo fuerte acá porque alguien podría copiar/pegar ese comando literal para
> la entrega del 18/08 y encontrarse con un traceback en vivo.

## 3. Reset completo — confirmado contra código real

**No existe un script de reset dedicado** en `scripts/` (se confirmó por listado del directorio: lo
único remotamente parecido es `generar_word_auth_reset.py`, que genera un documento Word de
auditoría, no ejecuta ningún reset). El procedimiento real son 2 pasos manuales, documentados en
`DEMO.md:157-165` y verificados acá contra el código que efectivamente ejecutan:

**Paso 1 — revertir enforcement local:**
```
python -m agent.main --revert
```
→ `agent/enforcement.py:151-171`: `icacls <protected_path> /remove:d <DOMAIN\user> /T /C`, borra
`acl_backup.txt` si tuvo éxito; `agent/main.py:236-239`: borra `country_override.txt` e
`islocalip_override.txt` incondicionalmente.

**Paso 2 — limpiar estado de scoring en Redis:**
```
POST /usuarios/{uid}/reset      (header X-API-Key: <SCORING_ADMIN_KEY>)
```
→ `api/app/scoring/routes.py:111-114` → `redis_state.py:220-221`:
`get_redis_client().delete(f"scoring:{uid}")`. Solo esa key. **No toca Postgres** (`historial_scores`
sigue teniendo las filas de la corrida anterior — es historial append-only, por diseño) **ni
configuración global** (`config:*` excluido explícitamente en `redis_state.py:171-174`) — confirmado
también por `DEMO.md:91`: *"`POST /usuarios/{uid}/reset` no revierte la configuración global. Sólo
limpia el estado del usuario."*

**Checklist de reset completo antes de repetir un ensayo:**
1. Detener el agente (`Ctrl+C` en su terminal — dispara el evento sintético `logout_occured` antes
   de salir).
2. `python -m agent.main --revert` (desde la raíz del repo).
3. `POST /usuarios/{uid}/reset` con el uid de prueba (ej. `demo-pfi`).
4. Si se bajaron los umbrales para la demo (`PUT /config/umbrales`), volverlos al default a mano —
   no hay reset automático de config.
5. Confirmar que no quedó enforcement colgado: correr `icacls C:\PFI_DEMO\confidencial` a mano y
   verificar que no aparece una entrada `deny` `(OI)(CI)F`, o que `C:\PFI_DEMO\acl_backup.txt` ya no
   existe (ver `docs/agente/hallazgos_agente_2.md` §5 para el detalle completo de esta verificación
   — no hay comando de auditoría automatizado, es inspección manual).

## Notas de convención

Serie numerada `hallazgos_scripts_N.md` por política de `docs/README.md` §3.
`hallazgos_scripts_1.md` (79 líneas) cubre hallazgos de arranque/dependencias de 2026-08-03; este
documento cubre un tema distinto (flujo de demo end-to-end, argumentos reales, reset) — se prefirió
un archivo nuevo para no mezclar ambos propósitos.
