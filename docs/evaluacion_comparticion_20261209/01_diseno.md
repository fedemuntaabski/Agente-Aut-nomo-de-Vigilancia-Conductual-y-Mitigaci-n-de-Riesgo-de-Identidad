# 1. Diseño preregistrado: tercera ronda y segundo analista

Fijado y commiteado **antes** de generar fichas y antes de que exista ninguna etiqueta nueva (07/12/2026). Fuente: `alternativas_proximo_goal.md` ítems 1–4 y `docs/mejora_matriz_20261207/06_recomendaciones.md` §4.

## Universo y scores

- Usuario-días de CLUE DEV posteriores al corte: **6.132** (`data/benchmark/ampliado/scores_impl_3d.parquet`, el default del 07/12: D1 + D5 + 3d). HOLDOUT no entra.
- Ya etiquetados (R1 403 + R2 E1 500 + R2 E2 100, sin duplicados): **963** usuario-días (incluye los 40 repetidos como un mismo día).
- **Link público**: el día tiene al menos un evento `shared_link`, `public_share_update_permission`, `public_share_password_changed` o `public_share_expiration_date_changed` (misma definición que `g_errores.py`). 153 días en DEV, 25 usuarios.
- **Alerta** del default: `nivel_decay` alto o crítico (65 días).

## Paquete para la analista (ronda 3, una entrega, a ciegas)

| bloque | regla | n | peso |
|---|---|---|---|
| **H1. Censo de compartición** | todos los días con link público sin etiqueta | 77 (21 usuarios) | 1 (certeza) |
| ↳ incluye | las 2 alertas del default sin etiqueta (las dos tienen link público) | (2) | |
| **H2. Aleatorio en scores bajos** | días sin etiqueta, sin link público y sin alerta del default, de los 25 usuarios con algún link público en DEV (N = 3.287). Estratos por `nivel_decay` del default (bajo 3.044, medio 243); 150 casos, proporcional con mínimo 25 por estrato → bajo 125, medio 25 | 150 | N_h / n_h |
| **total** | | **227** | |

- Semilla `20261209`. Identificadores `T001…` con el orden barajado; mismo enmascarado `Uxx` que las rondas anteriores (`mapa_uid.csv`).
- Fichas con `scripts/etiquetado/fichas.py` sin cambios (no lee scores). Paquete con `scripts/revision/f_paquete_ciego.py` (mismo HTML, protocolo §3–§5 y casos ancla, LEEME de una página). Clave `clave_h.csv` **sellada** (sha256 en este directorio al generarla) hasta el commit de congelado de la planilla.

## Paquete para el segundo analista (no la analista)

- **60 casos** de la unión R1 ∪ R2: los **20 positivos** y **40 negativos al azar** (semilla `20261209`; se excluye el caso `no_se_puede_saber`). Con los 20 positivos completos el acuerdo positivo tiene sentido; con 40 negativos al azar el kappa no se infla por casos triviales elegidos a dedo.
- Mismas fichas (regeneradas con IDs nuevos `A01…`), mismo HTML ciego, LEEME propio para alguien que no conoce el protocolo (la pregunta de triage, la tabla de veredictos y los criterios completos §3–§5 y §9). Sin propuesta, sin scores, sin la prevalencia.
- Clave `clave_a2.csv` sellada (sha256 al generarla).

## Análisis previsto (`scripts/revision/h_analisis.py`, se escribe y se prueba con etiquetas simuladas antes de recibir las planillas)

Pesos de la estimación: cada día etiquetado con certeza (todo salvo bloques aleatorios) pesa 1; los días sin etiqueta se asignan a una región y los representa un bloque aleatorio:

- **región A** (usuarios con link público, sin link ese día, sin alerta): la representa H2 por estrato de `nivel_decay` (N_h / n_h, con N_h contado antes de muestrear);
- **región B** (el resto sin etiqueta): la representan los casos del bloque C de la ronda 2 que caen fuera de la región A y del censo, por su estrato original (`estrato_e1`), con peso = días de B de ese estrato (más ellos mismos) / casos C de ese estrato. Los casos C que caen en A o en el censo pasan a peso 1.
- Comprobación: la suma de pesos = 6.132.

Medidas (todas con el default D1 + D5 + 3d; `no_se_puede_saber` fuera, y como sensibilidad, como negativo):

1. **Matriz cerrada de las alertas**: con el censo, las 65 alertas quedan etiquetadas; precision exacta del default (Wilson).
2. **3d sin sesgo de selección**: precision de `exposicion` sobre sus días post-corte (todos con link público, todos etiquetados tras el censo) y matriz del default dentro del estrato de link público (153 días, censo completo).
3. **Recall de la categoría compartición**: positivos con `categoria` o `categoria_2` = `comparticion_externa` detectados por el default, con Wilson.
4. **Recall ponderado** del default con los pesos de arriba e IC por bootstrap por usuario (2.000 réplicas), como `g_consolidar.evaluar`.
5. **Acuerdo entre analistas** (segundo analista contra la etiqueta de la unión): kappa de Cohen, AC1, PABAK y acuerdo positivo específico (`mc.acuerdo`), también por categoría compartición.

## Criterios de éxito (fijados antes de medir)

| # | medida | criterio |
|---|---|---|
| C1 | precision de 3d | ≥ precision del default (medida 1) |
| C2 | recall de compartición | se publica con IC de Wilson (sin umbral: es medición) |
| C3 | IC del recall ponderado | ancho ≤ 0,30 |
| C4 | kappa entre analistas | ≥ 0,6 para seguir usando el criterio de compartición |

**Advertencia que no resuelve el diseño:** el censo quita el sesgo de selección (antes solo se etiquetaron los días de compartición que algún scorer o el azar eligieron), pero el protocolo sigue usando la compartición pública como señal: la precision de 3d medida con etiquetas de la analista sigue siendo parcialmente circular. C4 es lo que dice si ese criterio lo comparte otra persona.
