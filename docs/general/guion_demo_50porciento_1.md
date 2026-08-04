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

Se corrió el escenario 3 veces en dry-run para esta sesión (2026-08-04), sumadas a 2 corridas históricas previas (2026-08-03) del mismo comando. Total 5 corridas:

| Corrida | Fecha | Score final | Nivel | Acción |
|---|---|---|---|---|
| 1 | 2026-08-03 | 88.42 | alto | terminar_procesos |
| 2 | 2026-08-03 | 92.43 | critico | terminar_y_denegar |
| 3 | 2026-08-04 | 92.16 | critico | terminar_y_denegar |
| 4 | 2026-08-04 | 89.42 | alto | terminar_procesos |
| 5 | 2026-08-04 | 89.47 | alto | terminar_procesos |

**Veredicto: 3/5 corridas terminan en `alto` — ese es el clímax principal a presentar.** `critico` es alcanzable con el mismo comando (2/5) pero no garantizado; no armar el guion asumiendo que va a pasar en vivo. Si sale `critico`, es un bonus a resaltar ("el sistema escaló más de lo esperado"), no el resultado a prometer de antemano.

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

## Orden recomendado (idéntico a DEMO.md, con el escenario ya fijado)

1. Levantar la API de scoring (recordar: si se migró a Upstash real para esta entrega, confirmar `GET /health` → `redis_modo=real` antes de arrancar; si hay problema de red, `SCORING_FAKE_REDIS=1` es el plan B instantáneo — ver `docs/api/hallazgos_api_1.md`).
2. Verificar `C:\PFI_DEMO\confidencial` existe y está vacía.
3. Arrancar el agente con `--dry-run-enforcement` (uid `demo-pfi`, `--hora-simulada 11`).
4. Ejecutar `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`.
5. Mostrar el dashboard en vivo: score subiendo, nivel escalando a `alto` (clímax esperado), columna "Acción" en `/alertas`.
6. Si se quiere mostrar historial, forzar cierre de día con un evento del día siguiente.
7. Mencionar RF-11: mostrar el log de respaldo de la corrida real (no repetirla en vivo).
8. Detener el agente, `python -m agent.main --revert`, `POST /usuarios/demo-pfi/reset`.
9. Volver umbrales al default si se tocaron.

## Referencias

- [DEMO.md](../../DEMO.md) — runbook general, base de este guion.
- [docs/agente/hallazgos_agente_1.md](../agente/hallazgos_agente_1.md)
- [docs/api/hallazgos_api_1.md](../api/hallazgos_api_1.md)
- [docs/frontend/columna_accion_alertas_20260803.md](../frontend/columna_accion_alertas_20260803.md)
- [docs/general/sesiones_3.md](sesiones_3.md) — cierre de esta sesión, con el detalle completo de las 3 corridas y del enforcement real.
