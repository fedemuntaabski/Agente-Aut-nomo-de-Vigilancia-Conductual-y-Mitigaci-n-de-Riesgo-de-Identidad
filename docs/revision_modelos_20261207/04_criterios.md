# D. Preregistro de propuestas (escrito antes de medir; 07/12/2026)

Todo se mide como el vigente (`scripts/benchmark/puntuar.py` y prototipos en `data/sandbox/20261207/d/`). No se toca el default.

## Criterios comunes (para cualquier propuesta)

1. **Gate RF-21** sobre CLUE DEV post-corte: FPR ≥ alto y su p90 semanal ≤ los del vigente + 0,01 (vigente: 1,81 % / 5,19 %).
2. **Etiquetas de la analista, ronda 1** (403, con el diseño de pesos original): **TP ≥ 10** (el vigente tiene 11; se tolera perder uno) **y FP ≤ 70** (el vigente tiene 94; baja de al menos 25 %). Se reportan precision, recall, F1 y MCC, sin ponderar y ponderados, con IC.
3. **Arranque en frío** (FPR ≥ alto, primeros 3 días, los 130 usuarios sin HOLDOUT; procedimiento de M2): ≤ 11,00 % (vigente 10,00 %).
4. **Demo** (solo si pasa 1 a 3 y toca el scoring en línea): `scripts/ensayo_demo_pep.py` y `scripts/demo_exfil.py` en local siguen llegando a crítico con VPN, y el caso sin VPN no queda en crítico (lección de M3).
5. **Ronda 2** (cuando se congele): la propuesta no puede tener menor recall que el vigente sobre la unión de las dos rondas ponderada. Es confirmatorio; no se usa para elegir parámetros.

Cualquier umbral nuevo se fija acá, antes de medir. Si alguno se ajusta con etiquetas, se hace con validación cruzada agrupada por usuario y se reporta como optimista.

## Propuestas

| id | hipótesis | cambio (prototipo) | parámetros fijados ahora | métrica primaria | toca |
|---|---|---|---|---|---|
| **D1** | H1 | **Puerta de línea base propia:** una alerta del vigente se mantiene solo si el día supera 2 veces el p90 propio (30 días activos previos) en eventos o en algún grupo de operación (lecturas, escrituras, borrados, compartición, admin, `login_failed`), o es récord en alguno. Con < 5 días de historia, la puerta no aplica. Variante D1b: además, un día no alertado pasa a `alto` si supera 5 veces su p90 de lecturas o de borrados con ≥ 100 operaciones | factor 2 (D1) y 5 (D1b), ventana 30, mínimo 5 días, piso 100 | FP y TP en la ronda 1 | lógica nueva en el servicio (estado por usuario); no cambia el contrato del evento |
| **D2** | H2 | **Automatismo conocido:** un tipo de evento con ≥ 100 ocurrencias en el día y coeficiente de variación de los intervalos < 0,2 (periódico), que el usuario ya tuvo con ese mismo patrón en ≥ 50 % de sus 30 días previos, se excluye del agregado antes del IF | 100, 0,2, 50 %, 30 días | alertas de U34 y FP totales | agregado (servicio y pipeline) |
| **D3** | H3 | **IF sin `type_entropy`, `avg_hour` ni `off_hours_ratio`**, reentrenado con los mismos días de train, semilla, contamination y árboles; recalibrado | 5 columnas; resto igual a Fase4 | FP y TP en la ronda 1, gate | artefactos y feature set (como v1c: el reentrenamiento automático habría que adaptarlo) |
| **D4** | H4 | **Decaimiento sin arrastre a alerta:** el nivel por decaimiento no puede superar `medio` si el día por sí solo no alerta (ni umbral ni piso); el score mostrado no cambia | — | FP por arrastre (vigente: 11 en DEV) | regla de nivel (parámetro de negocio: cambia el uso de `vida_media_dias`) |
| **D5** | H5 | **Percentil con rango medio** en `to_risk_percentile`: (izquierda + derecha) / 2 del bloque de empates | — | Δ entre plataformas (A3) y cambios de nivel (B6h) | `_score_common.py` (compartido con el pipeline) |
| **D6** | H6 | **Techo supervisado:** regresión logística (features del IF, `risk_iso`, ratios contra el p90 propio), validación cruzada agrupada por usuario (leave-one-user-out) | C=1, balanceo de clases | PR-AUC fuera de muestra | nada (solo medición) |

**Combinaciones:** si D1 a D4 pasan por separado, se mide la combinación de las que pasen, con los mismos criterios.

**Fuera de alcance:** un detector que copie las reglas del §4 del protocolo (circular). Las reglas de D1b se parecen a las del §4: **D1b es parcialmente circular** y se reporta separado y marcado.

**Riesgos declarados:**

- D1 usa la misma noción de línea base que el protocolo (circularidad parcial).
- D2 y D3 cambian lo que ve el IF, y el agente traduce la telemetría de host con otra semántica (brecha de dominio, M3).
- D4 y D5 tocan reglas compartidas con la demo.

## Entrega 2 (después de aprobar esta lista)

Unos 100 casos: los días que alerte alguna propuesta y que no tengan etiqueta (ni en la ronda 1 ni en la entrega 1), con prioridad por score. Mismo procedimiento que la entrega 1. El diseño se escribe y se commitea antes de generar las fichas.
