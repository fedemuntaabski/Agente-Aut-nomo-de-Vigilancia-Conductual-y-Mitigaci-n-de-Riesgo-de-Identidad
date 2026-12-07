# 3. Preregistro: mejoras que no necesitan etiquetas nuevas (ítems 5, 6, 7 y 10)

Fijado y commiteado **antes** de medir (07/12/2026). Todo se mide con la unión R1 ∪ R2 actual (962 casos, 20 positivos) y el default D1 + D5 + 3d (`scores_impl_3d.parquet`). Cuando vuelva la ronda 3 se re-mide con `h_analisis.py` y la unión ampliada. Ninguna de estas variantes cambia el default si no pasa **todos** sus criterios; las que tocan la API van detrás de un flag apagado por defecto hasta pasar.

## Ítem 5: cola de revisión de la banda media (no son alertas)

- **Cola**: por fecha calendario, los días en `medio` del default (sin alerta) ordenados por `risk_iso` (IF sin calibrar). Presupuesto **k = 1** caso por fecha para toda la población (y k = 2 como sensibilidad). El analista revisa los primeros k; no hay acción en el host.
- **Comparación** con el mismo presupuesto: la misma cola ordenada por `hibrido_decay` (el orden del score del default).
- **Medida**: positivos de la unión que caen en los elegidos (TP de la cola), elegidos con etiqueta y precision entre los elegidos con etiqueta. Los elegidos sin etiqueta se informan como desconocidos (sesgo: la unión sobrerrepresenta días de score alto).
- **Criterio**: con k = 1, TP(cola por `risk_iso`) > TP(cola por `hibrido_decay`) **y** ≥ 1 TP que el default no alerta.

## Ítem 6: volumen propio con umbral conservador (D1b')

- **Regla**: el día alerta (piso `alto`) si, con ≥ 5 días de historia, lecturas o borrados ≥ 100 **y** > 5 × su p90 de los 30 días activos previos (la razón de D1b, `scripts/revision/linea_base.py`), **y** `anom_iso` (el IF lo marca anómalo). Se suma al default (OR).
- ⚠ Se parece al §4 del protocolo (volumen fuerte para el usuario): evidencia parcialmente circular, igual que D1b.
- **Criterios** (de `alternativas_proximo_goal.md`): FP en R2 ≤ 6 **y** ningún TP perdido. Se informa además: alertas DEV, FPR ≥ alto, TP/FP de la unión y si recupera los FN de volumen.

## Ítem 7: arranque con umbral propio (alternativa a 3c-1)

- **Regla**: con historia (≥ 3 días), igual que hoy (calibrado con los nudos globales). Sin historia, el score crudo solo alerta si es ≥ **T_arranque = 95** (hoy alerta con el umbral común sobre un percentil crudo). Elegido sin etiquetas: es el umbral de crítico redondeado hacia arriba, para que el arranque solo alerte en la cola extrema.
- **Criterios** (de `alternativas_proximo_goal.md`): frío (`d_frio.py`) entre 3 % y 11 %; la demo en proceso llega a alto; FP de la unión ≤ 48.

## Ítem 10: crítico con dos señales

- Flag `SCORING_CRITICO_DOS_SENALES=1`. Si el nivel es `critico` pero hay menos de **dos** señales independientes entre {ubicación nueva, exposición (3d), `risk_score_hibrido` ≥ 90}, la acción es la de `alto` (no `terminar_y_denegar`). El nivel, el score y la notificación no cambian: solo la acción en el host.
- **Criterios**: (a) la demo en proceso con VPN (`ensayo_demo_pep.py`) sigue terminando con `terminar_y_denegar`; (b) en DEV, ningún día con acción destructiva por una sola señal (por construcción; se informa cuántos críticos de DEV pierden la acción); (c) suites verdes.
- Si (a) falla, el flag queda **apagado** y se documenta: con el default la demo llega a crítico solo por la ubicación.
