# Sesión 46 — prototipo de recentrado de z_agg (personal_baseline), sin aplicar (2026-08-21)

Rama `feature/cu03-reentrenamiento`. Continuación de `docs/general/sesiones_45.md` (Parte B),
que diagnosticó que `z_agg` (RMS de z-scores contra el Welford personal) no colapsa cerca de 0
para comportamiento típico en usuarios con historial maduro — propiedad estructural del RMS con
7-8 features, no un bug. Objetivo de esta sesión: cuantificar ese "piso" con Monte Carlo,
prototipar una corrección de recentrado, y medir su efecto real en `run_regression_test.py`.
**Todo en un script standalone (`zagg_recentrado.py`, fuera del repo, en el scratchpad de la
sesión), nada comiteado, nada pusheado, ningún archivo de `api/app/scoring/` tocado en disco.**

## 1. Fórmula real confirmada (código, no memoria)

`api/app/scoring/personal_baseline_service.py`:

```python
def _feature_z(stat: WelfordStat, x: float) -> float | None:
    if stat.n < 2:
        return None
    variance = stat.m2 / (stat.n - 1)          # sample variance (Bessel)
    if variance <= 0:
        return None
    return (x - stat.mean) / math.sqrt(variance)

def _rms_percentile(zs: list[float]) -> float:
    rms = math.sqrt(sum(z * z for z in zs) / len(zs))
    phi = 0.5 * (1 + math.erf(rms / math.sqrt(2)))   # == Phi(rms), CDF normal estandar
    return max(0.0, min(100.0, 100.0 * (2 * phi - 1)))  # P(|Z|<=rms)*100 (dos colas)
```

Confirmado (ver sesiones_45.md): para `big-maroon-lynx-radiocontroller`, `k=7` features
califican en ambos lados (`n_distinct_countries`/`country_changed` con varianza 0, excluidas
por el guard). Insight clave para el recentrado: si se samplea `x ~ Normal(mean, std)` del
propio Welford, cada `z` sintético es exactamente `N(0,1)` iid — así que `z_agg = RMS(k)`
sigue una distribución **chi/√k que depende solo de `k`**, no del uid ni de sus valores
concretos. Eso permite precalcular una tabla `E_RMS[k]` una sola vez (k=1..8) y reusarla para
cualquier uid.

## 2. Monte Carlo "antes" (fórmula actual), baseline real de sesiones_45.md

Welford reconstruido desde los `mean`/`std`/`n=59248` ya documentados en sesiones_45.md (no
re-simulados de cero — son números ya extraídos por instrumentación real del código).
`n_samples=20000`, features calificadas sampleadas de su propia Normal estimada.

**Lado ISO** (`E_RMS[7]=0.9518`):

| | p5 | p25 | **p50** | p75 | p95 |
|---|---|---|---|---|---|
| antes (fórmula actual) | 42.5 | 56.7 | **66.1** | 74.4 | 84.6 |

**Lado LSTM** (`E_RMS[7]=0.9534`):

| | p5 | p25 | **p50** | p75 | p95 |
|---|---|---|---|---|---|
| antes (fórmula actual) | 42.3 | 56.6 | **65.9** | 74.6 | 84.7 |

Confirma y cuantifica el hallazgo de sesiones_45.md: un evento verdaderamente típico (todo
sampleado de la distribución que el propio baseline dice que es "normal" para este uid) no cae
cerca de percentil 0 — su **mediana simulada es ~66**, incluso más alto que el ~57-58 que se
había visto en el único evento real documentado (ese evento real resultó, por azar, algo más
"tranquilo" que la mediana típica).

## 3. Prototipo de recentrado — 3 variantes probadas

`E_RMS[k]` calculado por Monte Carlo puro de `k` z's `N(0,1)` iid (200 000 muestras, mediana),
sin depender del uid. Se probaron las 3 variantes sobre la misma serie de `rms` simulados:

| variante | fórmula | mediana ISO | mediana LSTM |
|---|---|---|---|
| `subtract_floor` | `max(0, rms-E)` → `100*(2Φ(x)-1)` | 0.29 | 0.00 |
| `divide` | `rms/E` → `100*(2Φ(x)-1)` | 68.5 | 68.3 |
| `subtract_onetail` | `rms-E` (sin piso) → `100*Φ(x)` | **50.15** | **49.99** |

Solo **`subtract_onetail`** acerca la mediana a percentil ~50 (neutro, mismo rol que
`to_risk_percentile` poblacional: "típico" = mediana de la población, no un extremo). Las otras
dos variantes literales que pidió el encargo (`subtract_floor`, `divide`) no lo logran:
`subtract_floor` sobrecorrige hacia 0 (mapea "típico" a "percentil bajo", justo el otro extremo
del problema original), y `divide` prácticamente no cambia nada porque reescala en vez de
recentrar. Razón matemática: `subtract_floor`/`divide` siguen alimentando el mapeo de **dos
colas** (`2Φ(x)-1`), que da 0 solo cuando `x=0` exacto, no 50; `subtract_onetail` cambia también
el mapeo a **una cola** (`Φ(x)` sin el `2·-1`), que sí da exactamente 50 en `x=0` y sube/baja
simétricamente según el evento sea más o menos "ruidoso" que lo esperado para ese uid. La
estructura RMS y la falta de signo por-feature no se tocan en ninguna variante — solo se
recentra/remapea el escalar agregado ya calculado.

Se usó `subtract_onetail` para el paso 4 (variante ganadora, elegida por el propio script sin
descartar las otras de antemano).

## 4. `run_regression_test.py` con el prototipo (monkeypatch en memoria, `subtract_onetail`)

Bloqueo de entorno encontrado y resuelto: no existe `.venv` en el repo (mismo síntoma que
`reports/` faltante al empezar la sesión); se creó un venv aislado y descartable en
`C:\venv_zagg_proto` (fuera del repo, ruta corta para evitar el límite de path de Windows con
los includes de tensorflow) con las versiones ya pineadas en `scripts/requirements.txt`
(`httpx==0.25.1`, compatible con `starlette==0.27.0`; el `python` de sistema tenía
`httpx==0.28.1`, que rompe `TestClient(app=...)`).

**Resultado clave — convergencia de historial completo, `big-maroon-lynx-radiocontroller`:**

| | esperado | actual | diff | ¿pasa? (`tolerancia=0.5`) |
|---|---|---|---|---|
| sin parche (sesiones_45.md) | 31.421232 | 49.269925 | **17.848694** | no |
| con `subtract_onetail` (esta sesión) | 31.421232 | 39.783454 | **8.362223** | no |

El diff se **redujo ~53%** (17.85 → 8.36 puntos) — mejora real y sustancial, pero sigue sin
entrar dentro de `FULL_HISTORY_TOLERANCE=0.5`, así que el caso sigue clasificado `[MISMATCH]`.
Coherente con lo ya documentado en sesiones_45.md: el blend con `personal_baseline` no es la
única fuente del residuo (~12 de los 17.85 puntos originales venían de arrastre acumulado del
`hybrid_anchor` a través de todo el historial, no solo del evento final) — recentrar `z_agg`
ataca una parte real del problema, no todo.

**Efecto secundario encontrado, no buscado**: las 5 fechas de
`digital-harlequin-possum-procuratorfiscal` con `total_events<20` (rampa gradual de
`w_personal`, ya cerradas como "divergencia esperada" en sesiones_45.md Parte A) **empeoraron**
con el parche:

| fecha | diff sin parche (sesiones_45.md) | diff con `subtract_onetail` (esta sesión) |
|---|---|---|
| 2020-05-15 | 2.094091 | 4.356452 |
| 2020-05-19 | 3.981435 | 7.016127 |
| 2020-05-20 | 4.629019 | 8.012594 |
| 2020-05-22 | 5.874053 | 10.676416 |
| 2020-09-08 | 1.016147 | 6.029805 |

Aproximadamente el doble en cada fecha. El conteo total de discrepancias reales no cambió
(`FALLO: 6 discrepancia(s)` antes y después — mismas 6 fechas, misma clasificación `[MISMATCH]`
por el carve-out existente de `total_events<20`), pero la magnitud se redistribuyó: mejor en el
caso de historial maduro (el objetivo de esta sesión), peor en el caso de rampa temprana. No se
investigó la causa exacta de este empeoramiento en esta sesión (fuera de alcance) — hipótesis
razonable sin confirmar: con `n` chico el Welford personal es inestable, y el recentrado por
`E_RMS[k]` (calibrado para el régimen asintótico chi/√k) puede sobre-corregir cuando el baseline
personal todavía no convergió.

## 5. Recomendación concreta (sin aplicar)

Si se decidiera llevar esto a código real:

- En `personal_baseline_service.py`, agregar una tabla `E_RMS: dict[int, float]` (k=1..8,
  precalculada una vez offline por Monte Carlo de z's `N(0,1)` iid — no depende del uid, se
  hardcodea como constante, mismo criterio de transparencia que el resto de "Configuración: fija
  vs runtime" de `CLAUDE.md` para constantes sin evidencia empírica propia).
- Modificar `_rms_percentile(zs)` para calcular `k=len(zs)`, `centered = rms - E_RMS[k]` (sin
  piso), y devolver `100 * Phi(centered)` (mapeo de una cola) en vez de
  `100*(2*Phi(rms)-1)` (dos colas). `personal_risk_percentile`/`blend_con_personal` no
  cambiarían de firma.
- **No aplicar sin resolver antes el efecto secundario en `total_events<20`** encontrado en esta
  sesión — hoy el cambio es un trade-off, no una mejora limpia. Requeriría, como mínimo,
  correr el regression test completo (no solo el caso de historial maduro) antes de considerar
  esto listo, y decidir si el empeoramiento en la rampa temprana es aceptable o si necesita un
  tratamiento aparte (p. ej. no aplicar el recentrado hasta que el baseline personal tenga `n`
  suficiente para que `E_RMS[k]` sea representativo).
- Ninguna constante de esta sesión (`E_RMS[k]`) tiene evidencia empírica propia más allá de esta
  simulación — misma vara de "Configuración: fija vs runtime" que `W_PERSONAL_MAX`/umbrales.

## Estado final

- `git status --porcelain` idéntico antes y después (limpio) — ningún archivo de `api/` con
  cambios netos.
- Nada comiteado, nada pusheado.
- Script prototipo (`zagg_recentrado.py`) vive en el scratchpad de la sesión, fuera del repo —
  no se comiteó ni se dejó en `scripts/`.
- Venv descartable creado en `C:\venv_zagg_proto` (fuera del repo) solo para poder correr
  `TestClient` con las versiones correctas de `httpx`/`starlette` — no es parte del proyecto.
- Sin veredicto sobre si aplicar el recentrado — decisión que queda para el usuario, con el
  trade-off (mejora en convergencia de historial completo vs. empeora la rampa de
  `total_events<20`) ya cuantificado arriba.
