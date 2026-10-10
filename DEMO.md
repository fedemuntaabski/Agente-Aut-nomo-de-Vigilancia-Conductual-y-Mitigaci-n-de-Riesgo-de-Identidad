# DEMO.md — guía actual de la demostración del agente PEP

Este documento explica qué partes del flujo existen sólo para la demo y cuáles forman parte del sistema real. Es la referencia principal para ejecutar la demostración en vivo del agente PEP sin mezclarla con el comportamiento normal del producto.

La demo se apoya en el agente, la API de scoring, el frontend y algunos scripts auxiliares. El objetivo es reproducir una curva de riesgo controlada, mostrar mitigaciones locales y dejar el sistema listo para volver a ejecutarse.

## Qué es demo y qué es real

| Ítem | Veredicto |
|---|---|
| `--hora-simulada` en [agent/main.py](agent/main.py) | Solo demo / testing |
| Override de país con `--vpn` en [scripts/demo_exfil.py](scripts/demo_exfil.py) | Solo demo |
| Bajar umbrales desde [frontend/src/pages/ThresholdsConfigPage.tsx](frontend/src/pages/ThresholdsConfigPage.tsx) | Mecanismo real, valor de demo |
| Cierre manual de día con un `POST /eventos` futuro | Paso manual sólo para mostrar historial |
| `DEMO_ROOT` y la carpeta `C:/PFI_DEMO` | Restricción real de seguridad |
| `--revert` en [agent/main.py](agent/main.py) | Acción real del PEP para restaurar ACL |
| `SCORING_FAKE_REDIS=1` | Modo de prueba / rehearsal |
| Auth por `SCORING_API_KEY` y `SCORING_ADMIN_KEY` | Comportamiento real del backend |

## Base real del sistema

El agente traduce señales locales al vocabulario que el modelo entiende. El mapeo actual es:

- archivo creado -> `file_created`
- archivo modificado -> `file_written`
- archivo renombrado -> `file_renamed`
- archivo borrado -> `file_deleted`
- proceso iniciado -> `app_enabled`
- proceso terminado -> `app_disabled`
- arranque del agente -> `login_successful`
- parada del agente -> `logout_occured`

El PEP actúa por nivel sugerido, no por score numérico:

- `bajo` y `medio`: sin mitigación local
- `alto`: termina procesos que coinciden con la allowlist por marcador de línea de comandos
- `critico`: además deniega el acceso a la carpeta protegida usando `icacls`

La API activa sólo devuelve el nivel, el score híbrido, la cobertura y la acción sugerida. El historial diario se persiste cuando llega el primer evento de una nueva fecha UTC.

## Preparación de la demo

### Requisitos operativos

- Tener la API activa en `http://localhost:8001`
- Tener Redis disponible o usar `SCORING_FAKE_REDIS=1` para ensayos y regresión
- Crear la carpeta vigilada/protegida: `C:\PFI_DEMO\confidencial`
- Ejecutar el agente como usuario normal, no elevado

### Arranque mínimo

```bash
cd api
uvicorn app.scoring.main:app --reload --port 8001
```

```bash
# Con la key propia del agente (manage_agent_key.py alta <agent_id> --uid demo-pfi):
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11
# Demo local sin key de agente: usa SCORING_ADMIN_KEY, solo con la API en 127.0.0.1
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --allow-admin-key
```

```bash
python scripts/demo_exfil.py
```

Para simular salida por otro país durante la demo:

```bash
python scripts/demo_exfil.py --vpn RU
```

## Qué hace cada helper de demo

### `--hora-simulada`

El flag fija la hora declarada de los eventos sin alterar el orden ni los intervalos entre ellos. El valor por defecto es `None`, por lo que el agente usa la hora real si no se especifica.

Es útil para que la curva no dependa de la hora real en la que se ejecuta la presentación.

Si esa hora todavía no llegó en el día UTC (por ejemplo, antes de las 11 ART o después de las 21 ART con `--hora-simulada 11`), el agente usa la misma hora del día anterior: la API rechaza con 422 los eventos con más de 5 minutos de futuro.

### `scripts/demo_exfil.py`

Genera una secuencia de creación, modificación, renombre y borrado sobre la carpeta vigilada. También puede escribir `C:\PFI_DEMO\country_override.txt` para forzar un país simulado desde un ciclo dado.

Este script existe sólo para la demo. No debe apuntarse a una carpeta con datos importantes.

### `ThresholdsConfigPage`

El dashboard permite reconfigurar los umbrales de riesgo en caliente a través de `PUT /config/umbrales`. Eso es una capacidad real del sistema.

En la demo se usa para bajar el umbral de `alto` y volver visible un escalón que, con la curva normal, puede ser transitorio.

Importante: `POST /usuarios/{uid}/reset` no revierte la configuración global. Sólo limpia el estado del usuario.

**El reset no toca las sesiones ni las keys de agente.** `POST /usuarios/{uid}/reset` y `DELETE /usuarios/{uid}` borran solo las claves de ese uid (`scoring:{uid}`, su cooldown y, el `DELETE`, eventos recientes e historial); nunca `scoring:session:*` ni `scoring:agent_key:*` (`api/tests/test_reset_conserva_sesion_y_agent_key.py`). Si `demo_exfil.py --no-notify` da 401 en `/config/notificaciones`, la causa no es el reset sino la credencial que usa el script: el reset y el `PUT` usan `SCORING_ADMIN_KEY`, pero el `GET` usa `SCORING_API_KEY` si está definida (`_api_key()`), y una variable heredada de `api/.env` pisa a la de la consola. Un logout o un token vencido (8 h) dan el mismo 401. Antes de la demo, exportar las dos variables con la misma key real (o con un token de sesión vigente) y, de todos modos, desactivar `notif_niveles` desde el dashboard.

### `--revert`

Revierte la denegación local sobre la carpeta protegida y limpia el override de país si existe. Si la demo terminó con mitigación activa, este paso debe correrse antes de volver a lanzarla.

## Orden recomendado de la demo en vivo

1. Levantar la API de scoring.
2. Verificar que `C:\PFI_DEMO\confidencial` existe.
3. Arrancar el agente con `--hora-simulada 11`.
4. Ejecutar `scripts/demo_exfil.py` para generar actividad anómala.
5. Si hace falta, activar el país simulado con `--vpn RU`.
6. Si se quiere mostrar historial en el dashboard, forzar el cierre del día con un evento del día siguiente.
7. Detener el agente.
8. Ejecutar `python -m agent.main --revert`.
9. Ejecutar `POST /usuarios/demo-pfi/reset`.
10. Volver los umbrales al default si se modificaron.

## Ensayo previo

El ensayo recomendado para validar la demo sin tocar la máquina es:

```bash
python scripts/ensayo_demo_pep.py
```

Este script usa `SCORING_FAKE_REDIS=1`, corre contra la API real en proceso y muestra en qué evento se alcanza cada nivel. También avisa si se cruza el umbral de 50 eventos que completa un chunk LSTM.

Corre con la ventana de tiempo de la API activa (sin `SCORING_DISABLE_TIME_WINDOW`) y recorre el ciclo con el código real del agente, con el enforcement reemplazado por un registro en memoria: verifica puntaje, nivel, `accion_id`, efecto en el PEP y la confirmación en `GET /usuarios/{uid}/score`. Sale con código 1 si algo falla. El mismo flujo corre como prueba automatizada en `api/tests/test_e2e_pdp_pep.py` (necesita los artefactos de modelo).

Opciones útiles:

```bash
python scripts/ensayo_demo_pep.py --hora-art 16
python scripts/ensayo_demo_pep.py --sin-override
python scripts/ensayo_demo_pep.py --ciclos-exfil 3
python scripts/ensayo_demo_pep.py --ciclos-vpn 1
```

## Presupuesto de eventos y cobertura

El sistema cambia de cobertura cuando se completa al menos un chunk LSTM. En la práctica, eso se cruza al llegar a 50 eventos acumulados del usuario.

Para una demo reproducible conviene mantener la corrida por debajo de ese umbral. Si el entorno tiene mucho ruido de fondo, la cobertura puede pasar a `completa` antes de lo esperado y la curva de score dejará de parecer la de una corrida parcial.

Recomendaciones operativas:

- cerrar procesos de fondo que generen muchos eventos
- usar menos ciclos en `scripts/demo_exfil.py` si la máquina está muy activa
- revisar en el log del agente que la cobertura siga siendo `parcial` antes del país simulado

## Cierre de día para historial

`historial_scores` se escribe cuando se observa el primer evento de una nueva fecha UTC. Si la demostración ocurre dentro de un solo día, el historial no queda visible en la pestaña correspondiente del dashboard hasta que llegue ese cierre.

Si hace falta forzarlo durante la presentación, se puede enviar un `POST /eventos` con `time` del día siguiente, usando la API de scoring. Eso no cambia el comportamiento real del sistema; sólo adelanta el cierre de día para mostrar la persistencia.

## Modos degradados reales de la API

Estos modos no son de demo, pero conviene entenderlos porque cambian el comportamiento si el entorno está incompleto:

- `SCORING_FAKE_REDIS=1`: Redis se reemplaza por un stand-in en memoria.
- Sin `SCORING_API_KEY` ni `SCORING_ADMIN_KEY`: la API corre sin autenticación.
- Sin `SCORING_ADMIN_KEY`: `POST /eventos` y `POST /usuarios/{uid}/reset` quedan sin autenticación de administrador.

La API los anuncia al arranque mediante logs de advertencia.

## Limpieza después de la demo

Dejar el entorno como estaba:

- detener el agente
- ejecutar `python -m agent.main --revert`
- ejecutar `POST /usuarios/demo-pfi/reset`
- restaurar los umbrales por defecto si fueron modificados
- borrar manualmente cualquier artefacto temporal creado fuera de `C:\PFI_DEMO\confidencial`

## Referencias

- [README.md](README.md)
- [agent/main.py](agent/main.py)
- [agent/config.py](agent/config.py)
- [agent/collectors.py](agent/collectors.py)
- [agent/enforcement.py](agent/enforcement.py)
- [scripts/demo_exfil.py](scripts/demo_exfil.py)
- [scripts/ensayo_demo_pep.py](scripts/ensayo_demo_pep.py)
- [api/app/scoring/routes.py](api/app/scoring/routes.py)
- [api/app/scoring/history_store.py](api/app/scoring/history_store.py)
- [api/app/scoring/config_store.py](api/app/scoring/config_store.py)
- [frontend/src/pages/ThresholdsConfigPage.tsx](frontend/src/pages/ThresholdsConfigPage.tsx)
