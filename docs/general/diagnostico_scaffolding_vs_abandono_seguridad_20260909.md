# Diagnóstico: scaffolding planificado vs. código abandonado — 3 módulos de seguridad sin importar

Diagnóstico read-only, 2026-09-09. Nada borrado, movido ni modificado. Alcance: resolver, con
evidencia, la duda dejada abierta por la limpieza de repo del 2026-08-19 sobre
`api/app/security/anonymization.py`, `api/app/security/hmac_integrity.py` y
`api/security/crypto.py` — si son scaffolding ya empezado para trabajo de seguridad planificado
post-50%, o código abandonado. La decisión de qué hacer con ellos es del autor; este documento
solo junta evidencia.

## 1. Qué implementa cada archivo (contenido real)

### `api/app/security/anonymization.py` (19 líneas)

```python
class PIIAnonymizer:
    def __init__(self, salt: bytes = None):
        self.salt = salt or os.getenv("ANONYMIZATION_SALT", b"default_static_salt_for_dev")
        ...
    def anonymize(self, pii_data: str) -> str:
        # SHA-256 de salt + pii_data
```

Una clase, un método. Anonimiza cualquier string genérico (`pii_data`) con SHA-256 + salt. Salt
por default hardcodeado en código (`"default_static_salt_for_dev"`) si no hay env var. Sin
ninguna referencia a `uid` ni a ningún concepto del dominio del proyecto (`nivel_sugerido`,
`accion_id`, etc.) — podría anonimizar cualquier campo de cualquier sistema.

### `api/app/security/hmac_integrity.py` (27 líneas)

```python
class HMACIntegrity:
    def __init__(self, secret_key: bytes = None):
        env_key = os.getenv("HMAC_SECRET_KEY", "dev_secret_key")
        ...
    def generate_signature(self, payload: dict) -> str: ...
    def verify_signature(self, payload: dict, signature: str) -> bool: ...
```

Firma/verifica HMAC-SHA256 sobre un `dict` arbitrario (`json.dumps(payload, sort_keys=True)`).
Mismo patrón que el anterior: secret hardcodeado de dev como fallback, sin ninguna referencia al
dominio (no menciona `risk_score`, `eventos_crudos`, ni ningún payload real de este proyecto).

### `api/security/crypto.py` (58 líneas) — carpeta distinta, `api/security/`, no `api/app/security/`

```python
SALT_PATH = os.path.join(os.path.dirname(__file__), "keys", "pii_salt.bin")
HMAC_KEY_PATH = os.path.join(os.path.dirname(__file__), "keys", "hmac_key.bin")

def _get_secret(path, default):
    # si no existe el archivo, lo genera con os.urandom() y lo escribe en disco AL IMPORTAR
    ...

def hash_uid(uid: str) -> str: ...                                    # SHA-256 + salt sobre uid
def generate_risk_signature(uid_hash, risk_score, timestamp) -> str: ...  # HMAC sobre uid_hash:risk_score:timestamp
def verify_risk_signature(uid_hash, risk_score, timestamp, signature) -> bool: ...
```

A diferencia de los otros dos, este sí usa vocabulario del dominio real (`uid`, `risk_score`).
Tiene efecto secundario en **import-time**: si `keys/pii_salt.bin`/`keys/hmac_key.bin` no
existen, los crea con `os.urandom()` y los escribe a disco sin avisar. Un comentario se
autodescribe explícitamente como no terminado: *"This is for the code stub functionality"*
(línea 18).

**Solapamiento entre los tres**: `anonymization.py` y `crypto.hash_uid` hacen lo mismo (SHA-256 +
salt) con distinto nombre de parámetro. `hmac_integrity.py` y `crypto.generate_risk_signature`
hacen lo mismo (HMAC-SHA256 sign/verify) con distinta firma de función. No hay una sola
implementación coherente — hay dos bocetos de la misma pareja de primitivas, en dos ubicaciones
de carpeta distintas.

## 2. Origen exacto en git

| Commit | Fecha | Autor | Qué hizo |
|---|---|---|---|
| `b490cff` "Reestructuracion de carpetas + nuevo DATASET" | 2026-05-06 | **Santi6546** | Crea los 3 archivos en el mismo golpe. En la misma commit también crea `api/app/routes/dashboard.py`, `api/app/routes/ingestion.py`, `api/app/services/risk_scoring.py` y `api/app/services/impossible_travel.py` — un esqueleto completo alternativo de API (`routes/`+`services/`), anterior a que existiera `api/app/scoring/`. |
| `bdbdf34` "feat: Implement FastAPI application with health check and event ingestion endpoints" | 2026-07-30 | fedemuntaabski | Construye la arquitectura real. Mueve **todo** ese esqueleto a `legacy/`: `{api => legacy}/app/routes/*`, `{api => legacy}/app/services/*` (incluye `impossible_travel.py`). **`api/app/security/` y `api/security/` no se movieron** — quedan huérfanos en su carpeta original, sin sus hermanos de la misma commit original. |
| `69dac7e` "limpieza" | 2026-08-19 | fedemuntaabski | Borra `legacy/app/` completo (incluye el `impossible_travel.py` que había sido movido ahí), `scripts/DuckClue1.py`, `frontend/package-lock.json` — ejecuta la lista "Alta confianza" de la auditoría del mismo día casi entera. **No borra los 3 archivos de seguridad**, sin nota que explique por qué. |

El repo tiene 2 autores: `fedemuntaabski` (120 commits, autor de toda `api/app/scoring/` salvo
10 commits de Santi6546 en ese árbol) y `Santi6546` (29 commits, autor original de los 3
archivos en cuestión).

## 3. Rastro documental de "trabajo de seguridad planificado post-50%"

- Grep de `entrevista` en **todo** el árbol `.md` del repo → **cero resultados**. No hay
  ningún documento que mencione entrevistas a expertos de seguridad.
- Ningún RF/HU/CU en `CLAUDE.md` ni en `docs/` referencia estos 3 archivos como trabajo
  pendiente, ni como parte de un roadmap de seguridad.
- `CLAUDE.md`, sección Roadmap, dice explícitamente: *"Sin definir formalmente todavía:
  autenticación real, soporte multi-OS del agente, CI, 'Impossible Travel', multi-tenant. No
  asumir ninguno de estos como planeado ni descartado"* — no hay compromiso escrito de retomar
  seguridad post-50% que incluya estos módulos.
- Dos auditorías de limpieza, independientes entre sí, relevaron estos archivos y ambas
  coincidieron en confianza **"Alta"** para borrar, sin ninguna nota de "retener por trabajo
  futuro":
  - `docs/general/auditoria_repo_pre18.md` (2026-08-11): *"Borrar (alta confianza):
    `legacy/`, `api/app/security/anonymization.py`, `api/app/security/hmac_integrity.py`,
    `api/security/crypto.py`, ..."*.
  - `auditoria_archivos_no_usados.md` (raíz del repo, 2026-08-19, generada el mismo día de la
    limpieza real): los 3 archivos, fila por fila, con motivo *"nunca integrado a la app
    activa"* y confianza **Alta**.
- Contraste con cómo el proyecto sí documenta otras decisiones de seguridad diferidas: auth
  fail-open, mock IAM, anonimización de `uid` en `eventos_crudos` (RF-19) tienen cada una su
  propio bullet extenso y razonado en `CLAUDE.md`. El silencio total sobre estos 3 archivos
  específicos desentona con el nivel de trazabilidad que el resto del proyecto sí tiene.

## 4. Confirmación de la premisa (grep de imports actualizado, 2026-09-09)

```
grep -rn "anonymization\|hmac_integrity\|security.crypto\|security\.anonymization\|from api.security" \
  agent/ api/app/scoring/ frontend/src scripts/
```

Cero resultados. Ningún componente activo (`agent/`, `api/app/scoring/`, `frontend/src`,
`scripts/`) importa ninguno de los 3 archivos. La premisa de ambas auditorías previas sigue
vigente sin cambios.

## 5. Evaluación (a favor de cada hipótesis)

### A favor de "scaffolding planificado"

- `api/security/crypto.py` usa vocabulario del dominio real (`uid`, `risk_score`) — no es una
  plantilla 100% genérica como los otros dos.
- Sus comentarios muestran conciencia de requisitos de producción reales: mencionar vault,
  no hardcodear secretos, excluir key material vía `.gitignore` — alguien pensó, aunque sea
  superficialmente, en cómo se vería esto en serio.
- No se puede descartar que la conversación sobre "post-50%" y las entrevistas a expertos hayan
  ocurrido fuera de git (oral, Trello, Notion, chat) — el grep solo cubre lo versionado.

### A favor de "código abandonado"

- Nacieron como parte de un esqueleto de API entero (`routes/`+`services/`) que quedó 100%
  reemplazado y borrado tres meses después.
- Sus carpetas hermanas de la **misma commit original** (`routes/`, `services/`) sí fueron
  migradas a `legacy/` cuando se construyó la arquitectura real, y luego borradas en la limpieza
  del 2026-08-19 — `security/` se salteó ese movimiento en su momento, patrón más consistente
  con un descuido de refactor (alguien migró rutas y servicios, y se olvidó de la carpeta
  `security/`) que con una decisión consciente de "esto lo dejamos aparte a propósito".
- Contenido duplicado/solapado entre los 3 archivos (misma pareja de primitivas, dos veces,
  con nombres distintos) es más compatible con boceto exploratorio de dos organizaciones de
  carpeta en paralelo que con una pieza de diseño ya resuelta y lista para integrarse.
- Dos auditorías independientes, ninguna encontró evidencia de que estén ligados a trabajo
  futuro — ambas concluyeron "alta confianza, borrar".
- Ningún RF/HU, ningún TODO, ningún comentario en el propio código, ningún bullet de
  `CLAUDE.md` los ata a una fase o entrega futura — a diferencia del resto de decisiones de
  seguridad diferidas del proyecto, que sí están así documentadas.

## 6. Recomendación

La evidencia encontrada en el repositorio pesa hacia **código abandonado**, no scaffolding
deliberado para una fase de seguridad post-50%: el origen (esqueleto de API completo, ya
reemplazado y borrado en su mayoría), la ausencia total de cualquier referencia documental
(cero menciones a "entrevista", a un RF/HU, o a un plan post-50% específico de estos archivos)
y el patrón de "hermanos migrados y borrados, este quedó atrás" apuntan en la misma dirección.

Dicho esto, esto es evidencia de lo que está en git — no descarta una conversación o decisión
tomada fuera del repositorio. Antes de borrar, vale la pena que el autor confirme con quien
haya sido la fuente original de la referencia a "entrevistas a expertos de seguridad" (¿docente
del PFI? ¿nota de una reunión no versionada?) si esa expectativa sigue vigente. Si no hay tal
confirmación, no hay razón documentada para no sumar estos 3 archivos a la próxima limpieza,
siguiendo el mismo criterio ya aplicado a `legacy/` en `69dac7e`.
