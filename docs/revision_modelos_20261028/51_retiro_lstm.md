# Retiro del LSTM del camino por defecto

## 1. Juicio justo en LANL 2017 (F2)
`data/sandbox/20261031/g6/f2/lstm_lanl.py`, `f2_lstm.json`. Autoencoder chico en CPU, train dias 1-15, eval 16-30, 946 usuarios con ≥ 200 eventos (muestra de 1.000, semilla 42), 6.655 usuario-dias con ≥ 50 procesos, ventana de 50, 200 simbolos + `__otro__`. Exploratorio, [V].

| medida | valor | lectura fijada (`11f_`) |
|---|---|---|
| Spearman normal-permutado | 0,938 | retiro confirmado si ≥ 0,95: **no** |
| Varianza entre usuarios | 67,7 % | retiro confirmado si ≥ 90 %: **no** |
| Cambio diario mediano | 11,3 puntos de percentil | CLUE: 0 |
| FPR, cuantil movil 5 % | 4,16 % | sin ataques |
| Top 5 usuarios | 15 % de las alertas | CLUE: 68 % |
| Spearman log-volumen | −0,16 | |

**Matiz declarado:** el retiro no queda confirmado por la lectura fijada. Este modelo no se comporta igual que el de CLUE: varia por dia y sus alertas no se concentran. Dos razones: puntua por dia, mientras produccion acumula una media por usuario, que es la causa directa del cambio diario 0 [I]; y es otro modelo, sobre procesos. Aun asi el orden aporta poco: Spearman 0,94. **Se retira igual** por lo fijado en el plan: costo (TensorFlow, pico de 7 GB, 2 h 30 de reentrenamiento), sin XAI y FPR peor (`48_`), no porque se haya probado que no sirve.

Desvio: 24.441 parametros contra ≤ 20 k del protocolo. Sin efecto en la lectura [I]. LANL 2015 no tiene orden por proceso ni evento individual (`auth` agregado por minuto): recall contra red team **no medible**. Sigue sin saberse si el LSTM detecta.
