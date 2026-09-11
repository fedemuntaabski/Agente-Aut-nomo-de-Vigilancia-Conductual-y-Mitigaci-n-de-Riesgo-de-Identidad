# Diagnóstico de mergeabilidad: `feature/piso-ancla-y-xai`

Rama de análisis: `analysis/piso-ancla-xai-mergeabilidad`. Sesión puramente diagnóstica —
sin merge a ninguna rama real, sin commits fuera de la rama descartable usada para poder
correr el regression test. Origen del pedido: `feature/piso-ancla-y-xai` quedó sin commitear
en su momento y sin decidir si mergear; su regression test nunca se retomó desde entonces.

## 1. Estado real de la rama

`feature/piso-ancla-y-xai` (`origin/feature/piso-ancla-y-xai`, tip `d032923 commit cambios`,
2026-08-26) diverge del trabajo actual en el commit `8bc5509` ("documentacion"). Desde ese punto:

- La rama target tiene **1 solo commit propio** no mergeado (`d032923`).
- El HEAD actual (`analysis/rms-beff-por-madurez` al momento de esta sesión, `eea2060`) tiene
  **38 commits** de diferencia sobre esa misma base — ahí vive todo lo relevante: RF-13 (niveles
  configurables), RF-24/25 (umbral de aprendizaje configurable), hash-chain, auth por agente,
  IAM/Keycloak, Fase 2a/2b (blend personal + drift), XAI de `feature/xai-campos-adicionales`,
  HU-15 (persistencia de explicación/motivo), observabilidad, resiliencia agente↔API.

Un merge de prueba (`git cherry-pick d032923` sobre el HEAD actual, en la rama descartable)
produjo **conflicto en 4 de los 8 archivos que toca el commit**: `CLAUDE.md`,
`api/app/scoring/hybrid_service.py`, `api/app/scoring/routes.py`, `api/app/scoring/schemas.py`,
`frontend/src/types/schemas.ts`. Los otros 3 (`api/tests/test_hybrid_service_5a_ancla_piso.py`,
los 2 `.md` de docs) son archivos nuevos, sin conflicto.

## 2. Diff real de contenido y superposición con ramas mergeadas después

El commit target implementa dos cosas, confirmadas por lectura directa del diff:

**(a) 5.A — piso en el ancla del decay.** Constante `ANCLA_PISO_MINIMO = 70.0` (borde de "alto"
en `config_score_hibrido.json` al momento de escribirse). En el camino `COBERTURA_COMPLETA`, si
`iso_result.is_anomaly or is_anomaly_lstm_user`, `state.last_day_score = max(risk_score_hibrido_dia, 70.0)`
en vez del valor crudo — evita que una anomalía puntual se diluya en el decay del día siguiente.

**(b) 5.B — XAI mínimo.** Expone `personal_baseline_n_iso`/`personal_baseline_n_lstm` (n real del
Welford personal por lado) en `EventoScoreOut`/`UsuarioResumen`, propagado por `routes.py` y
`frontend/schemas.ts`.

Resultado del cruce contra las ramas mergeadas después:

- **`hybrid_service.py`**: tocado por 8 commits posteriores (RF-13, RF-24, Fase 2a/2b,
  resiliencia, observabilidad, HU-15, IAM). Consecuencia directa: `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`
  (constante que usa el diff target) **ya no existe** — RF-24/25 la eliminó a favor de
  `config_store.get_umbral_aprendizaje()`, runtime-configurable. `_peso_personal()` cambió de
  firma (1 arg → 2 args). Estos dos cambios son la causa exacta del conflicto en este archivo.
- **`schemas.py`/`routes.py`/`frontend/schemas.ts`**: la pieza XAI (b) quedó **superada por
  diseño distinto y más completo** ya mergeado (`feature/xai-campos-adicionales` + HU-15):
  HEAD ya expone `personal_baseline_n` (unificado, no separado iso/lstm), `w_iso_efectivo`,
  `regla_piso_aplicada` (bool, calculado post-hoc comparando nivel con/sin piso — **no** toca
  `last_day_score`, es solo explicativo) y `motivo` (string armado, incluye "Piso aplicado").
  Todos opcionales (`| None = None`), a diferencia del diseño target (`int` obligatorio, rompería
  con cobertura `sin_score`). **La parte (b) del commit target es 100% redundante hoy** — no
  aporta nada que no esté ya cubierto, con mejor diseño.
- **`config_store.py`**: no tocado por el commit target — sin conflicto ahí, pero sí hay
  interacción indirecta relevante (ver punto 4).

Tras resolver los 4 conflictos manteniendo HEAD en la parte XAI (redundante) y aplicando solo el
fix (a) adaptado a las firmas actuales, **el bloque sustantivo del piso (líneas de la condición
`if (iso_result.is_anomaly or is_anomaly_lstm_user) and coverage == COBERTURA_COMPLETA`) se
auto-mergeó limpio vía 3-way merge** — no conflictuó con nada de lo agregado después. El único
archivo con cambio neto real es `hybrid_service.py` (+20/-1 líneas); `routes.py` termina sin
diff neto (todo lo que agregaba ya estaba, y el import que traía quedó sin uso, se retiró).

## 3. Resultado del regression test

- **Suite pytest completa** (`api/tests/`, 31 tests incluyendo el nuevo
  `test_hybrid_service_5a_ancla_piso.py` que trae la rama): **31/31 PASS**, sin tocar nada más.
  El test aislado del fix (2 casos: con piso / sin piso, vía monkeypatch de `ANCLA_PISO_MINIMO`)
  pasa igual **contra el código actual**, confirmando que el mecanismo del fix sigue siendo
  válido semánticamente después de 38 commits de deriva.
- **`scripts/run_regression_test.py` (el gate real, end-to-end contra los 3 uids documentados)**:
  lanzado sobre el contenido mergeado — **seguía corriendo sin completar al cierre de esta
  sesión** (proceso vivo, sin output aún después de >35 min). Esto no es un fallo del fix: es
  un cuello de botella de performance ya documentado por el propio repo — la sesión
  `analysis/gap-5a-dia-intermedio` (26/08) registró el mismo patrón ("interrumpida por costo de
  cómputo", 169.737 llamadas individuales a Keras) y tuvo que resolverlo con un script de replay
  batcheado aparte (`scripts/analysis/gap_5a_replay.py`, ya en HEAD). `run_regression_test.py`
  no usa ese camino batcheado — reproduce evento por evento vía `TestClient`, incluyendo el uid
  `big-maroon-lynx-radiocontroller` (14.9MB, ~169k eventos).
- **Evidencia histórica ya existente** (`docs/general/feature_piso_ancla_y_xai_20260826.md`,
  de la propia sesión del commit target): esa sesión sí corrió `run_regression_test.py`
  completo, antes y después del fix, con **resultado idéntico bit a bit** — mismos 6 casos de
  discrepancia real (preexistentes, no causados por el fix), y **0 de 1.923 combinaciones
  uid-día** con diferencia entre con/sin el fix. El propio doc explica por qué: el fixture de
  15 uids no contiene ningún día real donde el piso dispare específicamente en el **último**
  evento del día (único caso que 5.A cambia).

**Conclusión de este punto**: no se pudo obtener una nueva corrida completa de
`run_regression_test.py` dentro de esta sesión por el tiempo de cómputo (no por un problema del
merge). La evidencia disponible — suite pytest 31/31, test aislado que reproduce el mecanismo
exacto pasando contra el código actual, y la corrida histórica idéntica de la sesión original —
es consistente y no muestra ninguna señal de regresión. Si se necesita la confirmación
end-to-end fresca, correr `run_regression_test.py` en una ventana de tiempo más larga (horas) o
adaptarlo para usar el camino batcheado de `gap_5a_replay.py`.

## 4. Coherencia con decisiones tomadas después (5.B/5.C y posteriores)

Dos hallazgos, uno crítico y uno de scope ya documentado por la propia rama:

**(i) El piso hardcodeado en 70.0 quedó desalineado por RF-13 (niveles configurables) —
no evaluado en su momento porque RF-13 es posterior.** `ANCLA_PISO_MINIMO = 70.0` asume que
"alto" (el nivel de `regla_piso.nivel_minimo`, que sigue siendo fijo) tiene 70.0 como borde
inferior — cierto hoy en `config_score_hibrido.json`, pero desde RF-13 los umbrales son
runtime-editables vía `PUT /config/umbrales` (`config_store.get_umbrales()`, override en Redis,
3 a 6 niveles, nombres y rangos arbitrarios). Si un admin sube el borde de "alto" a, por ejemplo,
85.0 desde el dashboard, el piso seguiría clavando el ancla en 70.0 — que ya no alcanza para
clasificar como "alto", vaciando el propósito del fix silenciosamente. Si lo baja a 60.0, el piso
sobre-corrige innecesariamente. **Esta interacción no existía cuando se escribió el commit
(26/08) y no fue evaluada en ninguna sesión posterior** porque el commit nunca se mergeó y nadie
volvió sobre él. Un merge "tal cual" reintroduciría una constante de negocio silenciosamente
desalineada con una feature runtime-editable ya en producción.

**(ii) Scope gap ya documentado por la propia rama, nunca cerrado.** El propio
`test_5a_evidencia_piso_ancla_20260826.md` reconoce que 5.A protege únicamente el **último**
evento del día — `state.last_day_score` se sobreescribe evento a evento sin memoria, así que una
anomalía a mitad de día seguida de un evento normal se diluye igual, con o sin el fix. Hubo un
intento de sesión dedicado a medir el impacto real de este gap
(`docs/general/gap_5a_dia_intermedio_20260826.md`, rama `analysis/gap-5a-dia-intermedio`) que
quedó **interrumpido por costo de cómputo, sin conclusión** (no se determinó qué fracción de
casos reales cae en este hueco). El script de replay batcheado que se extrajo de ese intento
(`scripts/analysis/gap_5a_replay.py`) ya está en HEAD pero nunca se volvió a correr para cerrar
la pregunta.

**(iii) Hallazgo adicional, no relacionado con mergeabilidad pero rescatado de la misma sesión**:
el commit trae un tercer bullet documental (5.C, nunca mergeado a `CLAUDE.md`) sobre una
asimetría de tasa base entre los dos triggers de `regla_piso` (ISO calibra ~2%, LSTM ~5%,
confirmado empíricamente 1.76% vs 3.84% sobre datos reales) — información huérfana, sin
contradecir nada de lo mergeado después. Se preservó como bullet nuevo en `CLAUDE.md` durante
la resolución de conflictos de esta sesión (en la rama descartable, no en ninguna rama real)
porque no estaba documentada en ningún otro lado del archivo actual.

## 5. Recomendación

**Mergear con ajustes puntuales — no tal cual, no descartar.**

El fix (a) sigue siendo válido y necesario (nadie lo reimplementó en los 38 commits posteriores;
`state.last_day_score` en HEAD sigue sin ningún piso), y el cherry-pick demuestra que es
mecánicamente aplicable con una adaptación menor. La parte (b) es descarte puro. Ajustes
concretos antes de mergear:

1. **Adaptar `hybrid_service.py`** a las firmas actuales: usar
   `_peso_personal(state.total_events, umbral_aprendizaje)` (ya resuelto en la rama de análisis),
   sin reintroducir `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` ni los campos `personal_baseline_n_iso/_lstm`.
2. **No portar la parte XAI (b)** — ya cubierta por `personal_baseline_n`/`w_iso_efectivo`/
   `regla_piso_aplicada`/`motivo` de `feature/xai-campos-adicionales` + HU-15. Portarla igual
   duplicaría el contrato con dos convenciones distintas para el mismo dato.
3. **Resolver el hallazgo (i) antes de mergear, no después**: reemplazar el literal `70.0` por
   el borde inferior real del nivel configurado en `regla_piso.nivel_minimo`, leído vía
   `get_umbrales(artifacts)[artifacts.config["regla_piso"]["nivel_minimo"]][0]` en vez de la
   constante fija — para que el piso seguiera siendo coherente aunque el admin cambie los
   umbrales en runtime. Sin este ajuste, mergear tal cual reintroduce silenciosamente un
   supuesto que RF-13 ya invalidó.
4. **Confirmar con una corrida completa de `run_regression_test.py`** (con tiempo suficiente,
   o vía una versión adaptada al camino batcheado de `gap_5a_replay.py`) antes de dar por
   cerrado el punto 3 de este informe — la evidencia actual es fuerte pero indirecta.
5. El hallazgo (ii) (scope gap del "último evento del día") y (iii) (asimetría ISO/LSTM) son
   limitaciones conocidas, no bloqueantes para mergear — documentar en `CLAUDE.md` como tal,
   igual que otras limitaciones aceptadas del proyecto, en vez de intentar resolverlas en el
   mismo cambio.

No se mergeó nada a ninguna rama real. La rama descartable `analysis/piso-ancla-xai-mergeabilidad`
(con el cherry-pick ya resuelto, commit `618f709`) queda disponible como punto de partida si se
decide avanzar con el merge ajustado.
