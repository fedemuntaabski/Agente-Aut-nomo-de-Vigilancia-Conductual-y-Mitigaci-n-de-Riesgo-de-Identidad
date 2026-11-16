# M7. Explicabilidad y operación

## Hecho en la primera sesión (16/11)
- Docstring de `scripts/ensayo_demo_pep.py`: el crítico de la demo sale de la regla de ubicación, no de "dos países en el IsolationForest".
- Pruebas sin artefactos para las ramas de cobertura, agregado y score ISO (commit 987df75).

## Cobertura de CI (16/11, segunda sesión)
Worktree limpio en HEAD 11666c9 (sin `data/`, modelos ni `.env`), mismos comandos que `.github/workflows/ci.yml`: `pytest api/tests` con las 4 exclusiones, `SCORING_FAKE_REDIS=1`, y `coverage report --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py" --fail-under=85`.

| | tests | cobertura combinada (líneas + ramas) |
|---|---|---|
| antes de las pruebas nuevas | — | 85,55 % |
| **ahora** | 520 ok, 34 skip | **86,48 %** (3.338 sentencias, 389 sin cubrir; 788 ramas, 71 parciales) |

El umbral sigue en 85 y no se bajó. Margen: 1,48 puntos.

## Explicabilidad de las alertas: criterio (escrito antes de medir, 16/11)
Población: todos los eventos puntuados del replay de M8 (51 usuarios DEV, mismo recorte que `pend/n1`), desde el 2021-08-03, con `nivel_sugerido` en `alto` o `critico`.

Una alerta es **coherente** si cumple todo lo siguiente:
1. `motivo` no está vacío;
2. `explicacion` tiene al menos un elemento;
3. **nombra su causa**. Sea `nivel_score` el nivel que daría el score solo con los umbrales 40/70/90:
   - si `nivel_sugerido == nivel_score`, la causa es el score (ISO) y basta el punto 2;
   - si `nivel_sugerido > nivel_score`, el `motivo` tiene que nombrar lo que lo subió: "Piso aplicado", "ubicacion nueva" o "primer acceso".

Se reporta el % de eventos con alerta y el % de usuario-días con alguna alerta que cumplen 1 a 3, desglosado por causa. **La meta es el 100 %.** Si no se llega, se listan los casos y la causa en el código. No se corrige nada en esta iteración sin pasar la regresión.

## Resultado de la explicabilidad (16/11)
**No se midió.** El autor cortó la iteración antes de que terminara el replay de M8 (sin promoción, las cifras del replay no cambian). El script queda listo: `data/sandbox/20261116/mejora/m8/replay_m8.py` (6 shards) y `m7_explicabilidad.py`, con el criterio de arriba. Por construcción del código (`hybrid_service.py`), toda subida de nivel por piso, regla de ubicación o novedad agrega su frase al `motivo`, y desde M1 el `GET /score` la conserva. Es una garantía de código, no una medición.
