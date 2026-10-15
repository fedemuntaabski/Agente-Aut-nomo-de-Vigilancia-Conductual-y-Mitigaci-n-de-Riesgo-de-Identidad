# Cierre v7.5 — revisión del módulo IAM

## Archivos
- `Requerimientos_CasosDeUso_HistoriasUsuario_v7_5.docx` (copia del v7.4 con las ediciones de abajo; los v7.4 quedan intactos).
- `requerimientos_v7_5_para_latex.md` (sobre el md v7.4; docx y md alineados fila por fila en lo editado).

## Cambios (docx y md)

| # | Dónde | Cambio |
|---|---|---|
| 1 | RF-28 (tabla y matriz) | varios proveedores y registro de tipos (Mock, Keycloak, Entra ID); por defecto desactivado, Keycloak activo en AWS. Estado: Keycloak validado en vivo (local 2026-10-14, EC2 2026-10-15); **Entra ID implementado sin validación en vivo (sin tenant)** |
| 2 | RF-29 | la falla del IAM se cachea 60 s (`IAM_FAIL_CACHE_TTL`), existía en código y no en el requerimiento |
| 3 | RF-31 / RF-32 | el atributo y el cierre de sesión dependen del proveedor (Keycloak: `ueba_risk_level` / logout; Entra: `extensionAttribute1` / `revokeSignInSessions`); en nivel alto no se cierran sesiones |
| 4 | **RF-33 nuevo** | administración de proveedores desde el dashboard (`GET/PUT /config/iam`, probar conexión, hot-reload, auditoría RF-17, secreto solo por referencia a variable de entorno). Estaba implementado y no figuraba en ningún RF |
| 5 | **RF-34 nuevo** | cadena de varios IAM (máx. 5, gana el primero que conoce al uid, la falla pasa al siguiente) |
| 6 | HU-16 | criterios 3 y 4 (cambio de proveedor sin reiniciar y auditado; proveedor del entorno visible como desplegado) |
| 7 | Alcance, CU-01 paso 4 y requerimientos del CU-01 | Keycloak activo en el despliegue AWS; RF-28 a RF-34 |
| 8 | Resumen, Anexo A y matriz | 34 RF — 33 Implementado, 1 Parcial (RF-21); fila v7.5; RF-33 y RF-34 |

## Código y respaldo
- `api/app/scoring/iam_providers.py` (`EntraIAMProvider`, registro `PROVEEDORES`, `proveedores_entorno`), `config_store.py` (tipo `entra`, `tenant`), `routes.py` (`GET /config/iam` muestra el entorno), `IamProvidersForm.tsx`.
- Tests: `api/tests/test_iam_providers.py` y `test_iam_config.py` (Entra con `requests` mockeado); suite de la API: 387 pasan con `SUPABASE_DB_URL=`. `lint` y `build` del frontend OK.
- Guía para agregar proveedores: `docs/general/guia_agregar_proveedor_iam.md`.

## Pendiente / límites
- **Entra ID no se probó contra un tenant**: la escritura de `extensionAttribute1` y los permisos de aplicación de Graph hay que confirmarlos. Hasta entonces figura como "sin validación en vivo" y no como Parcial en el resumen (el RF completo tiene Keycloak validado); si el evaluador lo exige, bajar RF-28 a Parcial.
- El .docx se editó con python-docx sobre la copia del v7.4: **no se validó contra el XSD ni se abrió en Word**; revisar el render antes de entregar (en especial la numeración de los criterios de HU-16 y las filas nuevas de las tablas).
- Anexo B: la nota de RF-30 ("no quedó registrado su texto exacto") se arrastra sin cambios.
