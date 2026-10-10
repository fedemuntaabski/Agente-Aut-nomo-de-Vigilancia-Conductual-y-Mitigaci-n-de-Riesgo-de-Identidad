# E75 / 18: sesión en vivo (D7)

Rama `e75/entrega`. Fecha: 2026-10-10. Sin secretos en este informe.

## 1. Resultado por paso

| Paso | Resultado | Evidencia |
|---|---|---|
| 0. Precondiciones | Parcial | Rama `e75/entrega`, ramas de seguridad, revert, gemini y ensayo mergeadas. Nada escucha en el 8001 (API local apagada). Carga de SSM pendiente. |
| 1. Ensayo local | OK | `ensayo_demo_pep.py` rc=0: primer `critico` en el evento #44 (90,03), `terminar_y_denegar` confirmado. `pytest tests/test_e2e_pdp_pep.py`: 2 passed. Se corrió con el `.venv` del repo (Python 3.12.3). |
| 2. Revert de ACL | OK (elevado) / FAIL (sin elevar) | Ver §2. |

## 2. Prueba manual de reversión de ACL

- **Consola sin privilegios de administrador: FAIL.** `icacls /restore` terminó con error 1300 (privilegios no asignados). `revert()` cayó al respaldo `/remove:d`, que borró también la denegación previa del usuario. Resultado: `FAIL: la denegacion previa (W) se perdio` y `acl_backup.txt` sin borrar. El acceso sí se restauró.
- **Consola elevada (UAC): `RESULTADO: PASS (5 chequeos)`.** Log: `ACL restaurada desde acl_backup.txt`, sin `respaldo /remove:d`; la denegación previa `FEDE-PC\FEDE:(DENY)(W)` sigue en `previo.txt`; acceso restaurado; `acl_backup.txt` descartado.
- **Código revisado** (`agent/enforcement.py:213-263`): coincide con el diseño documentado. `/restore` sobre el padre de la carpeta protegida, `/remove:d` solo si no hay backup o el restore falla. El 1300 es del entorno, no un defecto de la lógica.
- **Causa:** `icacls /restore` necesita `SeRestorePrivilege`, que solo tiene un proceso elevado. La denegación (`/deny`) y `/save` funcionan sin elevar; solo el `/restore` lo exige.

## 3. Cambios para la tesis (parcial)

- La reversión precisa de ACL (RNF-06, objetivo 4) está verificada **si el agente corre con privilegios elevados**. Hay que decirlo: sin elevación, el revert degrada a `/remove:d` y pierde las denegaciones previas del usuario.

## 4. Riesgos para la demo del 20/10 (parcial)

- **Agente y `--revert` deben correr en consola de administrador.** Si no, la reversión es imprecisa. Verificar con `IsInRole(Administrator)` antes de la demo.
- Python global (`C:\Python312`) rompe con TensorFlow y NumPy 2 (`np.complex_`). Usar siempre el `.venv`.
- `python-dotenv` avisa de líneas que no puede parsear en `.env` (inocuo en esta prueba, pero ruido en la demo).
