# Guion de demo — entrega del 50% (2026-08-18)

Guion operativo para la presentación en vivo de la entrega del 50%. Se apoya en `DEMO.md` (raíz del repo), que sigue siendo la referencia general de qué es demo y qué es comportamiento real del sistema — este documento agrega el escenario concreto ya validado, el clímax decidido y el estado de la evidencia de respaldo.

## Escenario validado

Comando de generación de actividad anómala, ya corrido y confirmado reproducible:

```bash
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7
```

Agente arrancado con:

```bash
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement
```

(sin `--dry-run-enforcement` solo si se quiere repetir mitigación real — ver advertencia en "Mitigación real" más abajo).

## Clímax: alto vs. crítico

El resultado exacto (nivel final, si pasa por `medio` en el camino, si dispara
`notificar_admin`) varía entre corridas — ver `docs/general/reportes/` para evidencia vigente
de corridas reales recientes (generadas por el tooling de auditoría de `sesiones_36.md`), en
vez de las tablas de resultados históricos que este documento tenía antes (2026-08-03/04, -07,
-08), ya superadas y retiradas de acá. Umbrales y mapeo `nivel→acción` configurables en runtime
vía `PUT /config/umbrales`/`PUT /config/acciones` — confirmar el mapeo vigente antes de la
demo, no asumir el histórico.

Nota sobre variabilidad: ya documentada en `docs/agente/hallazgos_agente_1.md` (ex `ensayo_ratelimit_20260803.md`) — el `Debouncer` de 40 eventos/min del agente y ruido de fondo de aplicaciones reales de la máquina (OneDrive, navegadores, etc., vía `AppAccessCollector`) hacen que el mismo comando no produzca exactamente el mismo score dos veces. Es un comportamiento esperado del sistema, no un bug — vale mencionarlo si un evaluador pregunta por qué el número cambia entre corridas.

Recomendación operativa para reducir ruido antes de la demo en vivo: cerrar aplicaciones de fondo que coincidan con `app_markers` (OneDrive, Dropbox, clientes de mail, etc.) para que la curva sea lo más limpia posible.

## /alertas y columna "Acción" — confirmado, no incierto

`GET /usuarios` expone `accion_sugerida` y el dashboard la muestra como columna "Acción" tanto en la vista principal como en `/alertas`. Esto ya está implementado y validado end-to-end (`docs/frontend/columna_accion_alertas_20260803.md`) — mostrar `/alertas` durante la demo como parte estable del flujo, no como feature en pruebas.

No hay advertencia pendiente sobre `accion_id=null`: ese bug fue corregido (`docs/api/hallazgos_api_1.md`, ex `rf11_accionid_alertas_20260803.md`) y confirmado ausente en las 5 corridas de esta tabla — todas devuelven `accion_id` poblado.

## Mitigación real — evidencia de respaldo para RF-11

Esta sesión (2026-08-04) corrió por primera vez el escenario completo con enforcement REAL (sin `--dry-run-enforcement`) — nunca antes se había hecho en el proyecto. Resultado:

- El score saltó directo de `medio` a `critico` (98.35) sin pasar por `alto` como paso intermedio observable.
- `Enforcer` ejecutó `terminar_y_denegar` de verdad: terminó el proceso `demo_exfil.py` (marcador `demo_exfil` en cmdline) y denegó `C:\PFI_DEMO\confidencial` vía `icacls` real (ACE `FEDE-PC\FEDE:(N)` confirmado con `icacls` antes de revertir).
- El agente llamó `POST /usuarios/demo-pfi/confirmar-accion` (RF-11) con el resultado real, sin errores — `estado=ejecutado`.
- Efecto secundario real observado: la denegación de carpeta alcanza también al propio agente (pierde acceso a su carpeta vigilada hasta el `--revert`) — comportamiento esperado por diseño (la ACL se aplica a nivel de usuario del SO, no solo al proceso atacante), documentado en `docs/agente/hallazgos_agente_1.md`.
- `python -m agent.main --revert` restauró el ACL exacto de baseline, confirmado con `icacls` antes/después.

**Hay log completo de esta corrida real disponible como evidencia fresca — usar para regrabar el video de respaldo de RF-11 (el video actual es anterior a la implementación de RF-11 y no lo cubre).**

Advertencia para quien repita esto: enforcement real mata procesos y aplica ACL de verdad sobre `C:\PFI_DEMO`. No correr sin `--dry-run-enforcement` salvo que sea intencional — para la demo en vivo del día de la entrega, usar siempre `--dry-run-enforcement` (el enforcement real ya quedó validado y grabado, no hace falta repetirlo en vivo frente al evaluador).

## Talking points si el jurado pregunta

**RF-09 — ¿por qué la ventana de eventos recientes tiene un límite, sin TTL?**

`GET /usuarios/{uid}/eventos-recientes` lee `scoring:{uid}:eventos` en Redis, mantenida con `LPUSH`+`LTRIM` — acotada solo por tamaño, sin expiración temporal. Es aditiva: no reemplaza el snapshot vivo (`scoring:{uid}`) ni el agregado diario de Postgres (`historial_scores`), que son la fuente real de verdad para el score. El límite es configurable desde el dashboard (`GET/PUT /config/eventos`, default 30 en esta entrega, antes fijo en 20) para no convertir Redis en un log ilimitado — ver `docs/api/hallazgos_api_6.md` §1.

**RF-12/RF-13 — ¿por qué no hay dimensión "rol"?**

No existe el concepto de "rol" en ningún punto del sistema — ni en el contrato del evento, ni en el listado de usuarios (`UsersListPage`, filtro solo por nivel de riesgo), ni en la configuración de políticas (`ThresholdsForm`/`AccionesForm`, mapeo score→acción, no score+rol→acción). Es una limitación de alcance documentada, no un bug pendiente de arreglar — ver `docs/api/hallazgos_api_4.md:159`. Encuadrarlo como decisión consciente del PFI: el modelo evalúa comportamiento, no jerarquía organizacional, y agregar esa dimensión requeriría un dataset con esa información, que no existe en CLUE-LDS.

## Orden recomendado (idéntico a DEMO.md, con el escenario ya fijado)

1. Levantar la API de scoring (recordar: si se migró a Upstash real para esta entrega, confirmar `GET /health` → `redis_modo=real` antes de arrancar; si hay problema de red, `SCORING_FAKE_REDIS=1` es el plan B instantáneo — ver `docs/api/hallazgos_api_1.md`).
2. Levantar el frontend (`cd frontend && npm run dev`, puerto 5173 por default — este paso no estaba documentado hasta esta revisión, ver `puntos_criticos_demo.md`).
3. Loguearse en el dashboard (usuario `admin` con la `ADMIN_PASSWORD` propia de `.env`) antes de arrancar el resto — dejar la sesión activa.
4. Verificar `C:\PFI_DEMO\confidencial` existe y está vacía.
5. Arrancar el agente con `--dry-run-enforcement` (uid `demo-pfi`, `--hora-simulada 11`).
6. Ejecutar `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`.
7. Mostrar el dashboard en vivo: score subiendo, nivel escalando a `alto` (clímax esperado), columna "Acción" en `/alertas`.
8. Si se quiere mostrar historial, forzar cierre de día con un evento del día siguiente.
9. Mencionar RF-11: mostrar el log de respaldo de la corrida real (no repetirla en vivo).
10. Detener el agente, `python -m agent.main --revert`, `POST /usuarios/demo-pfi/reset`.
11. Volver umbrales al default si se tocaron.

Antes del día de la demo, leer `docs/general/puntos_criticos_demo.md` — preguntas esperadas del jurado, cómo responderlas, y qué queda pendiente de verificar (incluye un hallazgo de seguridad urgente sobre `api/.env.example`).

## Nota de entorno — qué venv usar antes de la demo

El `.venv` de la raíz del repo es el estándar documentado (`README.md`); estaba vacío hasta que se
reparó y pobló en `sesiones_11.md` (2026-08-08), y es el que se usa en la práctica desde entonces
— todos los comandos de este guion asumen `../.venv/Scripts/python.exe`. Existe también un `.venv-api` en la raíz, usado puntualmente en `sesiones_6.md` para una verificación aislada porque el Python global del sistema tiene numpy/TensorFlow incompatibles con `app.scoring.artifacts`. Ambos venvs tienen las mismas versiones instaladas (`tensorflow==2.16.1`, `keras==3.15.1`, `numpy==1.26.4`), así que no hay riesgo funcional — pero para la demo, usar siempre `.venv` (raíz), no `.venv-api`, para no depender de un venv secundario que no es el flujo estándar.

**Cuidado con `.env` duplicado**: `api/.env` (nuevo, agregado para la config de SMTP de `notificar_admin`) le gana a `.env` (raíz, con `REDIS_URL`/`SUPABASE_DB_URL`/Upstash reales) si la API se arranca con `cd api && uvicorn ...`, porque `load_dotenv()` en `main.py` toma el `.env` más cercano subiendo desde `api/app/scoring/`, no el de la raíz — y `api/.env` no tiene esas claves, así que la API cae en `redis_modo=fake`/`postgres_configurado=false` en vez de real. Verificar `GET /health` → `redis_modo=real` antes de la demo; si sale `fake`, exportar las variables del `.env` de raíz al entorno antes de levantar uvicorn (tienen prioridad sobre `load_dotenv()`, que no sobreescribe variables ya presentes).

## Referencias

- [docs/general/puntos_criticos_demo.md](puntos_criticos_demo.md) — preguntas de jurado esperadas, cómo responderlas, y verificación pre-demo (leer antes del 18/08).
- [DEMO.md](../../DEMO.md) — runbook general, base de este guion.
- [docs/agente/hallazgos_agente_1.md](../agente/hallazgos_agente_1.md)
- [docs/api/hallazgos_api_1.md](../api/hallazgos_api_1.md)
- [docs/frontend/columna_accion_alertas_20260803.md](../frontend/columna_accion_alertas_20260803.md)
- [docs/general/sesiones_1-10.md](sesiones_1-10.md) — cierre de esta sesión, con el detalle completo de las 3 corridas y del enforcement real.
