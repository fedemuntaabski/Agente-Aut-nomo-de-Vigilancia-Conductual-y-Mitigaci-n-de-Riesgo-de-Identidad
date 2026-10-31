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

## 2. Implementacion (F3)
PDP unicamente. Contrato del evento, agente, `w_iso`, `vida_media_dias`, umbrales, regla de piso y `W_PERSONAL_MAX` sin cambios. Codigo LSTM y sus artefactos siguen en el repo.

| punto | cambio |
|---|---|
| `SCORING_TERCER_MODELO` | vacio o `markov`: camino nuevo. `lstm`: v1 exacto. `conftest.py`, `run_regression_test.py` y el demo v1 fijan `lstm` |
| TensorFlow | `_audit_common.py` lo importa dentro de las funciones; `artifacts.py` lo importa primero solo con `lstm` (orden con pandas en Windows). Default: arranca con `tensorflow` bloqueado en `sys.modules` (`test_sin_lstm.py`) |
| `artifacts.py` | sin LSTM no se cargan autoencoder, scaler, umbral ni referencia: quedan `None` |
| `/health` | no exige esos artefactos en el camino nuevo |
| Sin `markov_reference.json` | `FileNotFoundError` al arrancar, con mensaje que indica el script o el flag |
| `puntuar.py` | camino nuevo sin features ni inferencia LSTM (era el pico de 7 GB) |
| Novedad | `SCORING_DETECTOR_NOVEDAD` vacio = `nivel` en el camino nuevo, `0` en `lstm`. `recurso_de` lee `params.path`. Cuenta recursos de todas las clases, no solo destinos (`50_`). `=0` la apaga |
| Pipeline | sin Fase5, Auditoria2 ni Fase6: `fase6_sin_lstm.py`, `export_train_references.py --solo-iso` |

**Decision autonoma conservadora:** TensorFlow **sigue en `api/requirements.txt`**. Se verifico el arranque sin el, pero la suite y CI corren v1 (`lstm`), y `Dockerfile.api` y `user_data.sh.tftpl` instalan ese archivo: moverlo cambiaria la imagen de EC2 y CI sin necesidad ahora. Mover la linea a `requirements-lstm.txt` es el paso a dar cuando se decida el despliegue.

**Antes de desplegar esta rama:** EC2 corre v1. Sin `SCORING_TERCER_MODELO=lstm` en su entorno, el camino nuevo exige `markov_reference.json` (gitignorado) y la API no arranca si falta. El autor decide. Nada de esto se toco en EC2.

Cifras `lstm` y default: `54_`.
