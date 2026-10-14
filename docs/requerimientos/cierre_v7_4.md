# Cierre v7.4 — requerimientos, casos de uso e historias de usuario

Rama `feature/iam-keycloak-bidireccional`. v7.3 intacto.

**Entregables**
- `Requerimientos_CasosDeUso_HistoriasUsuario_v7_4.docx` (sobre el v7.3; validado contra el XSD y revisado renderizado con Word).
- `requerimientos_v7_4_para_latex.md` (sobre el md v7.3, que ya tenía la revisión 2026-10-10).
- Este archivo.

## Cambios (docx y md)

| # | Dónde | Cambio |
|---|---|---|
| 1 | Módulo 7 | **RF-31**: en cada cambio de nivel, la API informa el nivel al IAM (atributo `ueba_risk_level`), fail-safe con reintento en el próximo evento |
| 2 | Módulo 7 | **RF-32**: en crítico, la API pide al IAM cerrar todas las sesiones del usuario |
| 3 | RF-28 (tabla y matriz) | "Keycloak pendiente de validación en vivo" → "validado en vivo contra Keycloak 26.8.1 (2026-10-14)" |
| 4 | Alcance | se quita "validación en vivo contra Keycloak pendiente" de las limitaciones |
| 5 | CU-01 | paso 4 suma la sincronización con el IAM; RF-28 a RF-32; HU-17 |
| 6 | Épica 5 | **HU-17** con 3 criterios de aceptación |
| 7 | Matriz | filas RF-31/RF-32; resumen 32 RF — 31 Implementado, 1 Parcial (RF-21) |
| 8 | Portada / Anexo A | Versión 7.4 — 14 de octubre de 2026; fila v7.4 |

## Solo en el docx: revisión 2026-10-10 que faltaba

El md v7.3 tenía la revisión del 2026-10-10 (RF-02 y RNF-13 → Implementado, RNF-01 → Parcial, RNF-02 → Implementado, alcance y resumen) pero el **.docx v7.3 no**: seguía con RF-02 Parcial, RNF-13 No implementado y RNF-01/02 No verificable. Se comparó fila por fila (estado y texto de los 30 RF y 15 RNF): esas 4 filas eran las únicas diferencias. El v7.4 docx las incorpora con el mismo texto del md, más la fila "v7.3 (rev. 2026-10-10)" en el Anexo A. Docx y md v7.4 quedan alineados.

## Evidencia de RF-31/RF-32

- Código: `api/app/scoring/iam_providers.py` (`KeycloakIAMProvider.aplicar_riesgo`), `iam_service.py` (`sincronizar_riesgo_iam`, `NIVELES_REVOCAN_SESION`), `hybrid_service.py` (sync solo en transición, fuera de `_mutate`).
- Tests: `api/tests/test_iam_providers.py`, `test_iam_service.py`, `test_iam_eventos.py` (361 pasan).
- En vivo (2026-10-14): agente real + `demo_exfil.py`, trayectoria bajo→medio→alto→crítico reflejada en Keycloak, sesiones 1→0 en crítico, OTP exigido al re-login. Escena 7 de `docs/general/manual_grabacion_6_escenas.md`.
