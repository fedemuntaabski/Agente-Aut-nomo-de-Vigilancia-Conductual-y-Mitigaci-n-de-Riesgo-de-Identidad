# Pasada única LANL 2017 días 31-90 (F8 del noveno `/goal`)

**Reuso declarado: FPR, no confirmación.** P-82. Estos días ya se usaron en `37_`. Protocolo `11i_` enmienda 3, commit `de75203`, antes de correr. Script `g9/f8_pasada.py`, candado `f8_abierto.txt`, SHA-256 de la salida `506c482d07a481f1e07f4b641b38b576d7784831856b4d56a93c452ef8b1cf95`. Una sola corrida. Sin ataques: toda alerta cuenta como falso positivo. Cifras [V].

| α | control `37_`, OR | variante final, novedad regla API | alertas por día | semanas | cuentas en cola por día |
|---|---|---|---|---|---|
| 5 % | **3,73 %** | **3,51 %** | 276,1 | 2,29 % a 4,22 % | 240,9 |
| 1 % | **0,71 %** | **0,63 %** | 49,7 | 0,29 % a 0,93 % | 28,7 |

El control reproduce `37_` exacto.

## Lectura
- La novedad con la regla de la API queda bajo el α pedido en los dos niveles.
- **Deriva hacia arriba:** a α 1 % sube de 0,30 % a 0,93 % en 9 semanas; a α 5 %, de 2,29 % a 4,22 %. El umbral móvil no la frena del todo. Puede ser el arranque de la ventana: sin más días no se distingue [I].
- Cola, 7 días, ≥ 2 clases: 1.842 cuentas a α 5 %, 257 a α 1 %, CV semanal 0,29 y 0,25.

## No afirmar
- **No es la FPR del default en host.** Falta el ISO, y F7 muestra que el de CLUE no sirve en estos datos: el default en host alertaría mucho más.
- No confirma nada: estos días ya se habían mirado.
- Padre→hijo y popularidad no entran: no pasaron sus criterios.
