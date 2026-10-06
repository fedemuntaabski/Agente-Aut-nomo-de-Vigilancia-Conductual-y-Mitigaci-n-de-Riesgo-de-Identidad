# Plan B (Caddy sin CloudFront), sesión 2b

Fecha: 2026-10-06. Rama `integracion/plan-b-75`. Sin push. Terraform sin tocar y `user_data.sh.tftpl` sin tocar. Prender, desplegar y apagar se hicieron con aprobación explícita del autor en el momento.

Instancia `i-0b2a6179e41985b60`, host `3-147-149-208.sslip.io`.

## 1. Commit de la sesión 2
- Hash: **`c8c52f2d98281f0406cea97391a4d0e5fa6d2aed`** (`c8c52f2`), "infra: Caddy y dashboard del plan B instalados por SSM (sesion 2)".
- Contiene `infra/deploy/*`, `infra/.gitattributes` y `docs/infra/plan_b_sesion2.md`. Sin trailers `Co-Authored-By` ni "Generated with" (verificado con `git log -1 --format=%B`).
- `git status` limpio después del commit. Commit anterior: `6dd4b49`.

## 2. Diagnóstico: la API de la instancia estaba atrasada
En la sesión 2 no se había corrido `empaquetar_api.ps1` ni `desplegar_api.ps1`. Por SSM, solo lectura:

```
current -> /opt/scoring/releases/20260929-151957-ad3ec86
"commit":    "ad3ec86e3e330939a881004691aecd57faa8eec1"
"fecha_utc": "2026-09-29T18:19:58Z"
"requirements_sha256": "3020fbf8c3af80a7794e635fdc659da4793b1af94534f10408bff9b3bccd430a"
ExecStart: /opt/scoring/venv/bin/uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001
```

Comparado con HEAD (`c8c52f2`):
- **Código:** `git diff --stat ad3ec86 HEAD -- api scripts/_audit_common.py scripts/_score_common.py` da 33 archivos modificados (1970 inserciones, 245 borrados), entre ellos `scripts/_score_common.py`. Hay 25 commits que tocan esas rutas. La release de la instancia era anterior.
- **Artefactos del modelo:** los 12 sha256 de `SHA256SUMS` de la instancia coinciden con los del disco local. Esos 12 artefactos no cambiaron.
- **Requirements:** el sha256 local de `api/requirements.txt` (`833e03b2…`) no coincide con el de la release (`3020fbf8…`). Por eso el deploy reinstaló dependencias.

## 3. Re-release de la API
`empaquetar_api.ps1`:
```
Commit: c8c52f2d98281f0406cea97391a4d0e5fa6d2aed
Release: 20261006-110357-c8c52f2
Artefactos copiados: 12 (9 obligatorios). release.tar.gz: 1.99 MB, sha256 98e3fa6170d6...
Destino: s3://pfi-ueba-deploy-996918499646/releases/20261006-110357-c8c52f2/
```
`desplegar_api.ps1 -Release 20261006-110357-c8c52f2`:
```
[instalar_release] release.tar.gz verificado
[instalar_release] artefactos verificados
[instalar_release] instalando dependencias (varios minutos: TensorFlow)
[instalar_release] dependencias instaladas
[instalar_release] current -> /opt/scoring/releases/20261006-110357-c8c52f2 (anterior: /opt/scoring/releases/20260929-151957-ad3ec86)
[instalar_release] /health/ready OK
[instalar_release] OK: release 20261006-110357-c8c52f2 activa
```

| | Antes | Después |
|---|---|---|
| Release id | `20260929-151957-ad3ec86` | `20261006-110357-c8c52f2` |
| Commit (manifest) | `ad3ec86e…` | `c8c52f2d…` |

Verificación posterior (SSM y PC):
- `/opt/scoring/current` → `releases/20261006-110357-c8c52f2`. Se conserva la release anterior en el disco (retención de 2).
- Drop-in `override.conf` intacto: `ExecStart=` vacío + `--host 127.0.0.1 --port 8001`. `systemctl show` confirma el mismo `ExecStart`.
- `ss -tlnp`: uvicorn en `127.0.0.1:8001`, Caddy en `*:80` y `*:443`. `scoring-api` y `caddy` activos.
- `https://3-147-149-208.sslip.io/api/health/ready` → **200** (TLS verificado), cuerpo `{"status":"ready","artefactos_cargados":true,"redis_ok":true}`.
- `https://3-147-149-208.sslip.io/api/docs` → 404.

## 4. Dashboard desde el mismo commit
`desplegar_frontend.ps1` con HEAD en `c8c52f2` y sin cambios sin commitear en `frontend/`:
```
[OK] La clave de frontend/.env: no encontrada en dist/.
[OK] "/api" en dist/: encontrado.   [OK] Rutas de disco en dist/: ninguna.   [OK] Sin .env ni tfstate en dist/.
[OK] Subido a s3://pfi-ueba-deploy-996918499646/frontend/20261006-110606/
frontend activo: /srv/pfi-frontend-releases/20261006-110606
```
`https://3-147-149-208.sslip.io/` → 200 y sirve `assets/index-DO0bF9dk.js`, el mismo bundle del build local. Es el mismo hash que el deploy de la sesión 2: el código del frontend no cambió entre los dos commits, solo cambió la release en disco.

## 5. Estado final
Instancia `i-0b2a6179e41985b60`: **stopped** (`apagar.ps1` y `describe-instances` aparte). API y dashboard en la instancia salen de `c8c52f2`. Este documento queda sin commitear.

Notas: los `dist/` viejos del bucket de deploy (`frontend/<id>/`) y la release API anterior siguen en S3/disco. La Elastic IP cobra ~USD 3,65/mes aunque todo esté apagado.
