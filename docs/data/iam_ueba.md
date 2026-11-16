# IAM-UEBA Dataset: ficha y cómo integrarlo (16/11, sin descargar)

Relevado el 16/11 por pedido del autor: dataset UEBA con datos reales, ni sintéticos ni de laboratorio. Todavía no se descargó ni se usó. Esta nota deja la ficha y los pasos para integrarlo sin tocar el camino por defecto. Va en la tabla de `relevamiento_datasets.md`.

Marcas: [V] verificado en la fuente primaria (ficha de Zenodo + README del depósito, leídos el 16/11); [I] inferido o no verificado.

## Ficha

| campo | valor |
|---|---|
| Página general | https://zenodo.org/records/22871318 |
| DOI | https://doi.org/10.5281/zenodo.22871318 |
| Descarga directa | `events.csv` (227,6 MB, MD5 `c06ba9fedb7442c2d7bf755c0f0b501a`): https://zenodo.org/records/22871318/files/events.csv?download=1 — baja el archivo, no abre la ficha |
| README (descriptor) | https://zenodo.org/records/22871318/files/README.md?download=1 (10,8 kB, MD5 `648392a15a71be7252f3e209eba9f774`) |
| Código suplementario | https://gitlab.com/neus_cslab/iam-ueba-dataset-supplemental-material (MIT, figuras de caracterización) |
| Autores | V. J. Mayor Gallego, R. M. Estepa Alonso, A. J. Estepa Alonso (Univ. de Sevilla); J. E. Díaz-Verdejo (Univ. de Granada, NEUS-CSLab) [V] |
| Publicado | 22/09/2026, v1 [V] |
| Licencia | CC BY 4.0. **No se permite re-identificar** personas, cuentas, direcciones ni organizaciones detrás de los tokens, ni cruzar con otras fuentes con ese fin [V] |
| Origen | Log de auditoría de una plataforma IAM/SSO en la nube **en producción** ("real identity-platform telemetry"). El producto no se nombra [V] |
| Período | 2021-09-08 a 2024-10-25 (3,1 años) [V] |
| Volumen | 2.184.272 eventos; 110.072 tokens de usuario (27.892 con al menos una acción propia, 82.180 que solo aparecen como objeto); 74.483 sesiones; 74 países; 2.090 ciudades [V] |
| Etiquetas | Ninguna (ni ataques ni incidentes), igual que CLUE-LDS: sirve para FPR, carga y oscilación, no para recall [V] |
| Paper asociado | No confirmado. El grupo publicó "UEBA design for insider detection within IAM systems" (JITEL 2025); no está claro que describa este depósito [I] |

**Por qué cumple el criterio de `relevamiento_datasets.md`:** (1) son datos reales de trabajo normal, sin escenas ni testbed; (2) no trae etiquetas, así que no hay etiquetas construidas; (3) es CC BY 4.0, sin acuerdo ni suscripción.

### Esquema (17 columnas, en orden) [V]

`event_id`, `timestamp` (ISO-8601 `YYYY-MM-DDTHH:MM:SS`, **zona no declarada**), `event_source`, `actor` (token de usuario o `system`), `session`, `action`, `action_target` (token, vacío o `unknown`), `action_data` (token de rol, grupo, app o IP), `os_family`, `os_variant`, `os_version`, `browser_family`, `browser_version`, `is_mobile`, `geo_ip`, `geo_country`, `geo_city`.

- **Canales (`event_source`):** `system_jobs` 1.468.953 (planificador, `actor=system`); `provisioning_api` 546.290 (alta de cuentas máquina a máquina); `login_portal` 152.971 (login OIDC de usuarios finales); `service_api` 15.000; `admin_console` 1.058.
- **Acciones (34, vocabulario cerrado):**
  - sesión: `log_in`, `log_out`, `close_session`, `flag_session_mismatch`, `exceed_session_limit`, `exceed_failed_password_limit`;
  - contraseña: `notify_password_expiring`, `complete_password_reset`, `request_password_reset`;
  - permisos: `assign_/unassign_` de `role`, `group` y `app`;
  - usuarios: `create_user`, `delete_user`, `update_user`, `enable_user`, `lock_user`;
  - configuración: `update_settings`, `update_app`, `delete_app`, `disable_app`, `update_site`, `update_policy`, `create_role`, `delete_role`, `create_access_key`, `configure_otp`, `force_otp_reconfigure`;
  - red: `request_country_access`, `resolve_country_access`, `remove_ip_from_blacklist`.
- **Tokens:** `<tipo:N>`, estables en todo el archivo, de los tipos `user`, `session`, `ip`, `role`, `group`, `app`, `country` y `city`.
- No hay un verbo de login fallido: el fallo solo aparece como `exceed_failed_password_limit` [V].

### Cita (generar el BibTeX desde la ficha de Zenodo, botón "Export")

Mayor Gallego, V. J., Estepa Alonso, R. M., Estepa Alonso, A. J. y Díaz-Verdejo, J. E. (2026). *IAM-UEBA Dataset* (v1) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.22871318

## Cómo encaja con el sistema

| contrato `EventoIn` / modelo | IAM-UEBA | nota |
|---|---|---|
| `uid` | `actor` | Excluir `actor=system`, el 67 % de las filas |
| `time` | `timestamp` | Agregar `Z` asumiendo UTC [I]. Verificar con la distribución horaria de `login_portal` antes de usar `avg_hour` u `off_hours_ratio` |
| `type` | `action` | Vocabulario disjunto del de CLUE (ver abajo) |
| `location.countryCode` | `geo_country` | Token, no ISO-3166. La regla de ubicación solo compara igualdad, así que sirve tal cual |
| recurso para novedad | `action_data` (app o rol) | Equivale a destino o carpeta |
| `isLocalIP`, `role` | sin equivalente | `role` podría reconstruirse con `assign_role`/`unassign_role` |

**Qué no se puede hacer directo:** aplicar el IsolationForest de producción. Fue entrenado en CLUE (44 tipos de archivos y compartición), y `type_encoding` y `features.py` (`FILE_EVENT_TYPES`, `LOGIN_EVENT_TYPES`) no conocen los verbos IAM. Daría `n_file_events = 0` siempre y tipos fuera de vocabulario. Pasaría lo mismo que con LANL 2017 en host (53,66 % de días con alerta, `limitaciones.md`). Es un **tercer dominio**, no reemplaza a CLUE.

## Pasos para integrarlo (todo en sandbox; el default y los artefactos de producción no cambian)

0. **Descarga y control.** Bajar a `data/iam_ueba/` (no versionado) y verificar el MD5. Perfilar con el mismo criterio que `scripts/evidencia/perfilado_clue.py`: % de filas con país y ciudad por canal, actores humanos con ≥ 3 días, y la distribución horaria para inferir la zona.
1. **Medición barata y de más valor: tasa de disparos de la regla de ubicación.** Pasar los `log_in` de `login_portal`, ordenados por tiempo, por `ubicacion_service.actualizar` (ventana de 90 días y la misma condición de historia). Da la cifra que hoy está en "No medir: no hay datos del dominio" (`limitaciones.md`; `pendientes_medicion_codigo.md`, "No medir"): cuántos usuario-días reales dispararían crítico por un país nuevo. No necesita entrenar nada. Criterio sugerido, a escribir antes de medir: "si la tasa supera el 1 %, la regla en `critico` se declara ruidosa para IAM".
2. **FPR de la novedad de recurso** con `action_data` como recurso (`novedad_service`, cuantil móvil poblacional). También sin entrenar.
3. **IF propio de IAM (opcional, más trabajo).**
   - Adaptador análogo a `scripts/export_clue_combinado.py` (el paso RF-19 que llama `reentrenamiento_scheduler.construir_comandos_pipeline`). Debe escribir la misma forma JSON-lines que `clue.json`, con `uidType="name"` y `type=action`.
   - Agregar el vocabulario IAM a una variante de `features.py` (`log_in` como login y sin eventos de archivo) **solo dentro del sandbox**. Cambiar `features.py` en producción rompe el contrato del evento (regla del repo).
   - Split DEV/HOLDOUT propio con `scripts/benchmark/generar_split.py` y un corte temporal fijado antes de mirar.
   - Entrenar con `scripts/evidencia/iso_sin_pais.py` / `scripts/fase6_sin_lstm.py` y puntuar con `scripts/benchmark/puntuar.py`.
4. **Qué no cambia:** el contrato del evento (`agent/collectors.py`), el default, `config_score_hibrido.json` y los artefactos de producción. Promover algo solo vía el gate RF-21, con evidencia documentada.

## Salvedades

- Es telemetría de identidad, no de archivos ni de host: mide otra cosa que el agente.
- La zona horaria no está declarada [I].
- Los países son tokens: no se puede saber si un cambio es un viaje plausible.
- Sin etiquetas: igual que en CLUE, toda alerta cuenta como falso positivo.

## Uso 1 (16/11): protocolo escrito antes de medir

El autor descargó el depósito. Está en `data/iam_ueba/` (`events.csv` y `README.md`, sin versionar). MD5 de `events.csv` verificado: `c06ba9fedb7442c2d7bf755c0f0b501a`. Scripts en `scripts/evidencia/iam_ueba_*.py`; salidas en `reports/iam_ueba/`. No se entrena nada y no cambia ningún artefacto ni el default.

1. **Perfilado:** filas por canal; % con `geo_country` por canal; actores humanos (≠ `system`) con ≥ 3 días activos; distribución horaria de `log_in` en `login_portal` (si el pico cae entre las 6 y las 10, se asume UTC con usuarios de Europa; si no, se declara la zona como desconocida).
2. **Tasa de disparos de la regla de ubicación:**
   - Se pasan, en orden de tiempo, los eventos de actores humanos con país conocido por `ubicacion_service.actualizar`. La historia se mide con `markov_service.historia_iso` sobre los días con cualquier evento, igual que en la API.
   - Unidad: usuario-día UTC con al menos un evento con país.
   - **Criterio fijado antes de medir:** si más del 1 % de esos usuario-días dispara la regla, se declara que la regla en `critico` sería ruidosa en un dominio IAM real. Es una limitación, no un cambio del default: el default no se toca con esta evidencia.
   - Se reporta también el % de usuarios con al menos un disparo, y el % por año.
3. **Novedad de recurso:** no se mide en este uso. En el default es informativa (no cambia el nivel), así que su tasa no mueve ninguna cifra del sistema. Si se quisiera medir: `recurso_de` acepta `params.path`, y con `{"type": action, "params": {"path": action_data}}` cada app o rol queda como un recurso `carpeta:<app:N>`, sin tocar código.

### Resultados del uso 1 (16/11)

`python scripts/evidencia/iam_ueba_uso1.py` → `reports/iam_ueba/uso1.json`.

| medida | valor |
|---|---|
| Filas por canal | `system_jobs` 1.468.953 · `provisioning_api` 546.290 · `login_portal` 152.971 · `service_api` 15.000 · `admin_console` 1.058 (coincide con la ficha) |
| % con país por canal | `login_portal` 95,3 % · `admin_console` 79,7 % · `service_api` 10,2 % · `provisioning_api` 0,02 % · `system_jobs` 0 % |
| Actores humanos / con ≥ 3 días activos | 27.892 / 6.703 |
| Eventos humanos / % con país | 666.583 / 15,2 % |
| Hora de `log_in` (si es UTC) | Pico entre las 7 y las 10 (11–12 % por hora); de las 0 a las 4, menos del 0,3 % por hora. Es compatible con una jornada europea en UTC, así que se mantiene el supuesto UTC [I] |
| **Regla de ubicación: usuario-días que disparan** | **1.120 de 61.539 = 1,82 %** (2022: 1,79 %; 2023: 1,57 %; 2024: 2,12 %; los usuario-días con país empiezan en 2022) |
| Usuarios con al menos un disparo | 845 de 26.287 con país (3,2 %) |

**Veredicto con el criterio fijado antes (> 1 %): ruidosa.** En telemetría real de identidad, un país conocido nuevo para el usuario aparece en casi 2 de cada 100 usuario-días con país. Sin etiquetas, toda alerta cuenta como falso positivo, aunque parte puede ser legítima (viajes, VPN, roaming móvil). Con el nivel mínimo en `critico`, eso serían unos 2 críticos por cada 100 usuario-días. **El default no se cambia con esta evidencia** (protocolo). Queda como limitación de la regla y argumento para bajar `SCORING_PAIS_NUEVO_NIVEL` a `alto` en un despliegue IAM real, una decisión que es del autor.

Salvedades: es otro dominio (SSO, no archivos ni host), con país como token y zona horaria supuesta. La historia de la regla se cuenta sobre días con cualquier evento humano, igual que en la API.

## Otros candidatos revisados el 16/11 y descartados

- **TRACE IT** (IEEE DataPort, 10.21227/bdg8-0565): 10 usuarios en un "entorno de laboratorio institucional", features usuario-día ya derivadas, etiquetas por reglas y acceso con suscripción [V].
- **Login Data Set for RBA** (Wiefling et al., Zenodo 6782156): sintetizado a partir de un SSO real; IP, navegador y tiempos generados al azar [V].
- **CERT, TWOS, AIT LDS, LANL 2015**: ya descartados en `relevamiento_datasets.md`.
