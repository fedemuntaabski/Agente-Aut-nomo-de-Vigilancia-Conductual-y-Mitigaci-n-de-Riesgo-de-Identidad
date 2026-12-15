# 6. Ítem 7: arranque con umbral propio (no pasa)

Preregistrado en `03_preregistro_mejoras.md` (T_arranque = 95, elegido sin etiquetas). Código detrás de `SCORING_ARRANQUE_UMBRAL` (apagado; vacío o 0 = sin efecto): `calibracion_service.umbral_arranque` y `limitar_arranque`, llamado en `hybrid_service.process_event` solo en el camino iso. Test: `api/tests/test_critico_dos_senales.py::test_limitar_arranque`.

| criterio | umbral | medido | pasa |
|---|---|---|---|
| frío (`d_frio.py --arranque 95`, 130 usuarios, 210 días sin historia) | 3 % – 11 % | **0 %** (0 alertas; default 10 %, 21 alertas, IC 6,0–14,1 %) | no |
| la demo en proceso llega a alto | sí | queda en `medio` | no |
| FP de la unión ≤ 48 | — | no se mide: ya falló | — |

**Conclusión:** con T = 95 el arranque queda ciego (igual que 3c-1, por el otro lado). No se prueban otros T: elegirlo mirando el frío sería ajustar contra la misma medida que lo evalúa. El flag queda apagado y el default no cambia.

Comandos: `python scripts/revision/d_frio.py --arranque 95` y `python scripts/revision/d_frio.py` (referencia).
