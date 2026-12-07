# A. Qué corre exactamente en AWS

Fuentes: bitácora (`00_bitacora.md`), 07/12/2026.

## A1. Código

Entre el commit de la release (`a8d2365`, antes `75f9703`) y HEAD, en `api/`, `scripts/_score_common.py`, `scripts/_audit_common.py`, `scripts/benchmark/` y `models/` cambiaron 15 archivos (`git diff --stat a8d2365 HEAD`). Los cambios en `api/app/scoring/`:

- `auth.py`, `notifications.py`, `novedad_service.py`, `ubicacion_service.py` y `features.py`: solo docstrings y comentarios; se sacaron referencias a documentos de proceso.
- `iam_providers.py` y `config_store.py`: se retiró el proveedor IAM `mock`.

**Ninguno cambia el scoring.** Lo que se mide localmente con HEAD equivale a la release.

## A2. Release en S3

| dato | valor | fuente |
|---|---|---|
| release | `20261116-165354-75f9703` | `releases/` del bucket de deploy; `manifest.json` |
| commit | `75f9703` = `a8d2365` tras la reescritura del historial | `manifest.json`; `commit-map_viejo_a_nuevo.txt` |
| integridad del paquete | sha256 `dd7fbba7…` igual al publicado; `SHA256SUMS` OK | `sha256sum` |
| código | idéntico a `git archive a8d2365` (`api/`, `_score_common.py`, `_audit_common.py`) | `diff -rq` |
| artefactos | 13 de 13 iguales a los locales: IF, scalers, `type_encoding`, `config_score_hibrido.json`, `iso_train_reference`, `iso_calibracion.json`, LSTM y opcionales | `scripts/revision/a2_integridad_release.py` |

Conclusión parcial: **lo desplegado = commit a8d2365 + los artefactos locales actuales.** Falta saber qué configuración (`SCORING_*`) usa la instancia: eso se ve en A3.

## A3. EC2 (autorizada por el autor; 07/12, 09:58–10:06 ART, 8 min)

Se prendió con `prender.ps1` (`/health/ready` por HTTPS: 200) y se apagó con `apagar.ps1`; `estado.ps1` confirma `stopped`. Todo por SSM Run Command. Salidas crudas en `data/sandbox/20261207/aws/a3_ssm_salida.json` y `a3_ssm2_salida.json` (no versionado).

**Cambio de diseño respecto de lo acordado, a menos invasivo:** el replay no se mandó por `POST /eventos`. Corrió en la instancia, en proceso, con el venv y la release activa, con Redis en memoria y sin Postgres, SMTP ni IAM (`scripts/revision/a3_replay.py`). Así se compara el cálculo del modelo sin crear una key de agente, sin escribir en Upstash ni en Supabase y sin disparar notificaciones. El tramo HTTP (Caddy y auth) quedó probado solo por `/health/ready`. **Desvío del plan, aceptado por el autor el 07/12 (11:33):** no se repite el replay por `POST /eventos`.

| dato | EC2 | local | fuente |
|---|---|---|---|
| release activa | `/opt/scoring/releases/20261116-165354-75f9703` | — | `readlink -f /opt/scoring/current` |
| servicio | `active`; `/health/ready` 200 | — | `systemctl is-active`; curl por loopback |
| Python | 3.11.16 | 3.12.3 | `python -V` |
| numpy, pandas, scipy, scikit-learn, joblib | 1.26.4, 2.2.2, 1.13.0, 1.4.2, 1.4.2 | iguales | `pip freeze` / replay |
| artefactos en el host | 13 de 13 iguales a los locales | — | `sha256sum` en `/opt/scoring/current` |
| flags del modelo en el proceso | **ninguna**: camino `iso` por defecto (novedad informativa, ubicación `critico`) | — | `/proc/<pid>/environ` |
| otras variables | `SCORING_STRICT_AUTH=1`, `IAM_PROVIDER=keycloak`, `NOTIF_COOLDOWN_SEC=600`, scheduler y docs apagados | — | ídem (las keys, enmascaradas) |
| umbrales vivos (Redis) | 40 / 70 / 90 (= `config_score_hibrido.json`) | — | `scoring:config:umbrales` |
| acciones vivas | bajo, medio y alto: `alertar`; crítico: `terminar_y_denegar` | — | `scoring:config:acciones` |
| notificación | solo `critico` | — | `scoring:config:notif_niveles` |
| umbral de aprendizaje | 21 | — | `scoring:config:umbral_aprendizaje` |

### Paridad del cálculo (replay de 684 eventos reales)

Secuencia: usuario `apparent-apricot-lamprey-artexer` (CLUE DEV), del 09/09 al 16/09/2022, 6 días activos. Termina en el caso C224, alerta ISO de nivel alto (`scripts/revision/a3_preparar_eventos.py`). Se corrió con la configuración viva sembrada en los dos lados (`a3_comparar.py`).

| medida | resultado |
|---|---|
| niveles, acciones y piso distintos | **0 de 684** |
| eventos con \|Δ score\| > 1e-9 | 7 de 684 |
| \|Δ score\| máximo | 0,387 puntos |

**Causa de las 7 diferencias** (`scripts/revision/a3_raw_iso.py`, corrido en los dos lados): ocurren en el primer evento de cada día. Para un día de un solo `login_attempt`, la `decision_function` del IF da 0.18093593699458083 en la EC2 y 0.18093593699458077 en local: difieren en el último bit. Como **190 valores de `iso_train_reference` están empatados** en ese valor, `to_risk_percentile` cae de un lado o del otro del bloque de empates y el riesgo pasa de 54,573 a 54,960. Con un solo empate (el día del 15/09) la diferencia es de 0,002.

**Lectura.** La EC2 calcula lo mismo que el código local: mismos niveles en todo el replay. Pero el percentil del ISO no es robusto a empates en la referencia: una diferencia de un bit entre plataformas mueve el score hasta 0,39 puntos. Un día con un score cerca de un umbral puede cambiar de nivel entre la medición offline (Windows) y la nube (Linux). Queda como hallazgo de corrección para B6 y D: el percentil podría usar el rango medio de los empates.

## Conclusión de A

Lo desplegado = **commit a8d2365 + artefactos locales + camino `iso` por defecto, sin flags, + umbrales 40/70/90**. Por lo tanto, la evaluación offline de B con HEAD, los artefactos locales y el camino `iso` explícito mide lo que corre en AWS, salvo la diferencia de empates de arriba (hasta 0,39 puntos en días con valores empatados).
