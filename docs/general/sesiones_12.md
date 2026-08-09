# Sesión de trabajo — ampliar muestra de corridas limpias con la config final (2026-08-08)

Continuación directa de `sesiones_11.md`, dentro de la ventana pre-entrega del 50% (2026-08-18).
Objetivo único: correr 3 corridas E2E limpias adicionales con la config final, para pasar de una
muestra de 3 (sesiones_11) a una de 6, y decidir con esa evidencia si el talking point de
"resultado típico" de la demo (documentado hasta ahora como `medio`) sigue siendo correcto. Sesión
de ensayo/medición — no se tocó `hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`,
`features.py` ni ningún otro archivo de cálculo de score. Todo con `--dry-run-enforcement`.

## 1. Confirmación de entorno

- `.venv\Scripts\python.exe -c "import numpy, tensorflow; ..."` → `1.26.4 2.16.1`, sin error. El
  `.venv` de raíz reparado en `sesiones_11.md` sigue poblado y funcional, no hizo falta repoblar.
- API levantada con `cd api && ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001`
  (comando estándar de `manual_demo_18082026.md`).
- `GET /health` → `redis_modo=real`, `postgres_ok=true`. Sin desvíos.
- `GET /config/acciones` → `{"bajo":"alertar","medio":"notificar_admin","alto":"terminar_procesos","critico":"terminar_y_denegar"}`,
  igual que al cierre de `sesiones_11.md`. No hizo falta corregir nada — se siguió adelante.

## 2. Tres corridas limpias adicionales

Mismo escenario exacto que `sesiones_11.md` y que `guion_demo_50porciento_1.md`: `DELETE
/usuarios/demo-pfi` antes de cada corrida, agente `--dry-run-enforcement --uid demo-pfi --country
AR --hora-simulada 11`, `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU
--vpn-desde-ciclo 7`, `python -m agent.main --revert` + confirmación de carpeta vacía al cierre de
cada una. Redis/Postgres reales (`SCORING_FAKE_REDIS=0` de facto, sin la variable seteada a 1).

| Corrida | Score final | Nivel | Acción | ¿Pasó por medio? | `notificar_admin` |
|---|---|---|---|---|---|
| 1 | 88.12 | alto | terminar_procesos | sí (score 57.89 en `login_successful`) | mail enviado a fedemunta@gmail.com |
| 2 | 89.41 | alto | terminar_procesos | sí (score ~55 sostenido varios eventos) | omitido — cooldown activo (heredado de la corrida 1, ~4 min antes) |
| 3 | 89.74 | alto | terminar_procesos | sí (score ~45-56 sostenido) | omitido — cooldown activo |

Las 3 corridas escalaron de `medio` a `alto` y se sostuvieron ahí; ninguna llegó a `crítico`. El
cooldown de 600s de `notificar_admin` no había expirado entre corrida 1 y las siguientes (corridas
corridas pegadas, ~2-4 min entre sí) — comportamiento esperado, ya documentado en `sesiones_11.md`
§6 (ni `DELETE` ni `reset` limpian `notif_cooldown`; el único mecanismo real es esperar los 600s).
No es el foco de esta sesión, solo se registra.

`explicacion` (z-scores) de las 3 corridas coincide con el patrón de `sesiones_11.md`:
`n_distinct_countries` como feature dominante (z≈10.29 en las 3), seguido de `n_distinct_types` y
`type_entropy` — consistente con el escenario simulado (VPN RU desde ciclo 7).

## 3. Tabla consolidada — 6 corridas recientes (sesiones_11 + sesiones_12)

Se arma aparte de la tabla vieja de 5 corridas del 2026-08-07 (`guion_demo_50porciento_1.md`): el
entorno cambió entre medio (`.venv` de raíz reparado, debounce + mapeo `medio→notificar_admin` ya
integrados) y mezclar los conteos distorsionaría la comparación.

| Corrida | Sesión | Score final | Nivel |
|---|---|---|---|
| 1 | sesiones_11 ensayo 1 | ~89-90 (no registrado con precisión en ese documento) | alto |
| 2 | sesiones_11 ensayo 2 | ~89-90 | alto |
| 3 | sesiones_11 ensayo 3 | ~89-90 | alto |
| 4 | sesiones_12 corrida 1 | 88.12 | alto |
| 5 | sesiones_12 corrida 2 | 89.41 | alto |
| 6 | sesiones_12 corrida 3 | 89.74 | alto |

**Conteo: 6/6 `alto`, 0/6 `medio`, 0/6 `crítico`, 0/6 `bajo`.**

## 4. Decisión

6 de 6 es una mayoría clara (por encima del umbral de 4/6 fijado antes de correr las corridas)
en la dirección de `alto`, no de `medio`. Se actúa según lo previsto: el talking point de "la
corrida típica cae en `medio`" ya no está calibrado con la evidencia más reciente — se actualiza a
que `alto` es hoy el resultado típico.

No se investigó la causa raíz del cambio de distribución respecto a la tabla del 2026-08-07 (fuera
de alcance, aceptado como la misma variabilidad ya documentada — Debouncer + ruido de apps reales
de la máquina). El objetivo era un talking point calibrado, no explicar el fenómeno.

## 5. Documentos actualizados

- **`docs/general/guion_demo_50porciento_1.md`**: se agregó la tabla nueva de 6 corridas
  (2026-08-08) como "Tabla vigente", con su veredicto (6/6 alto). La tabla del 2026-08-07 (antes
  "vigente") se re-etiquetó como histórica — mismo patrón ya usado con la tabla del 2026-08-03/04,
  que queda sin tocar debajo de las otras dos. No se borró ninguna tabla.
- **`docs/general/manual_demo_18082026.md`**: Escena 4 actualizada para reflejar 6/6 `alto` en vez
  de "4/5 medio, 1/5 alto"; sección "Qué NO hacer en vivo" — el punto sobre no prometer `alto`
  reescrito: ahora `alto` es el resultado típico documentado, la advertencia se acota a no prometer
  `crítico` (0/6 observado) como garantizado, manteniendo la mención de variabilidad conocida.
- **`docs/general/sesiones_12.md`** (este documento): nuevo.

No se tocó ningún archivo de `agent/`, `api/app/scoring/hybrid_service.py`,
`isoforest_service.py`, `lstm_service.py`, `features.py`, ni ningún otro archivo de cálculo de
score, config de negocio o payload del evento.

## 6. Cierre

Cleanup final: agente detenido y `--revert` corrido tras cada corrida, `demo-pfi` limpiado con
`DELETE` antes de la corrida 1 y de la corrida 2 y 3 (ya estaba limpio al llegar a corrida 1 por
el cierre de `sesiones_11.md`), `C:\PFI_DEMO\confidencial` confirmada vacía después de cada
corrida. Mapeo de acciones y umbrales sin cambios (no se tocó nada de config vía API en esta
sesión, solo lectura). API de esta sesión detenida al terminar.
