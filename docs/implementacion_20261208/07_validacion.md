# Fase 4: validación del default nuevo (D1 + D5 + 3d; 3b disponible con lista vacía; 3c apagada)

| criterio | resultado | fuente |
|---|---|---|
| D1 reproduce el prototipo | 59 alertas DEV, 0 diferencias día a día con `alertas_variantes.parquet` (columna D1) | `comparar_d1_prototipo_impl_d1d5.json` |
| Gate RF-21 (DEV post-corte) | FPR ≥ alto 1,06 %, p90 semanal 2,13 % (vigente anterior 1,81 % / 5,19 %) | `criterios_3d.csv` (`impl_3d` = default nuevo) |
| R1 | TP 11 / FP 47 (≥ 10 / ≤ 70) | ídem |
| R2 | TP 2 / FP 3 (vigente 0 / 6) | ídem |
| Unión | TP 13 / FP 50 / FN 7; precision 0,206; recall 0,650; recall ponderado 0,250 (vigente 0,211); no pierde ningún TP | ídem |
| Frío | 10,00 % (21/210; ≤ 11 %) | `d_frio.py` |
| `run_regression_test.py` (iso) | 67.066 eventos, 1.923 usuario-días, 0 diferencias de nivel, máx. \|Δ\| 0,0 | `reports/regresion/regresion_iso.json` |
| Latencia local `POST /eventos` (RNF-01) | p95 **13,90 ms** (≤ 13,51 + 20 % = 16,21); media 12,70; p99 19,06; 1.000 eventos sin errores | `scripts/evidencia/bench_rnf01_resultado_iso_20261207.json` |
| Suite api | 585 passed; cobertura combinada 88 % (≥ 85) | pytest local con artefactos |
| Suite agente | 206 passed; líneas 93,14 % (≥ 85) | `scripts/cobertura_lineas.py` |
| Frontend | lint, `tsc -b` y build en verde; **112 tests, líneas 98,3 %** (statements 97,11 %, branches 90,54 %, functions 98,23 %). Se agregaron tests de páginas y formularios para cumplir el ≥ 85 % del goal (antes 35 tests, 34,92 %); sin cambios en código de producto ni en la configuración de cobertura | `npm test` local |

## Demo

**Ensayo en proceso** (`scripts/ensayo_demo_pep.py`, motor y agente reales, Redis en memoria; `reports/implementacion_20261208/ensayo_*.txt`):

| guion | default nuevo |
|---|---|
| por defecto (5 ciclos + VPN RU) | alto #15, **crítico #41 con VPN**, `terminar_y_denegar` confirmado (igual al vigente) |
| largo sin VPN (14 ciclos) | crítico #81 (score > 90 sin VPN): **igual al vigente**; limitación previa ya documentada (`05_propuestas.md` de la revisión, decisión del autor 07/12) |
| `--exponer` + VPN | exposición y alto #11, crítico #42 |
| `--exponer` sin VPN | alto #11, **no llega a crítico** |

**Demo del video 3 (Lucía, `demo/`) en proceso** (`scripts/implementacion/ensayo_lucia.py`: siembra real de `demo/sembrar.py`, 12 días de historia, y el ataque de `demo_exfil_sueldos.ps1`): medio antes de la VPN y **crítico desde el primer evento con RU** (regla de ubicación), `terminar_y_denegar`. Idéntica con D1 y 3d apagados (`ensayo_lucia_default.txt` vs `ensayo_lucia_sin_d1_ni_3d.txt`). Lucía tiene ≥ 5 días de historia, así que D1 sí se le aplica; no cambia nada porque el crítico es de la regla de ubicación, que va después de la puerta.

**`demo_exfil.py` real en el host** (API local con Redis en memoria en :8011, agente vivo sobre `C:\PFI_DEMO`, `--vpn RU --vpn-desde-ciclo 3`):

- Con `--exponer`: el agente reportó `public_share_accessed` a 1.1.1.1:443 con `archivos_abiertos=[informe_existente.txt]` y la API fijó el piso con el motivo "exposición: conexión a 1.1.1.1 sobre contenido existente (informe_existente.txt)". **El detector dispara en el host.** Crítico y `terminar_y_denegar` ejecutado (procesos terminados, carpeta denegada, confirmación en `GET /score`). `reports/implementacion_20261208/demo_exfil_local_exponer_vpn_*.txt`.
- Control sin `--exponer`: crítico también. **En los dos casos el crítico llegó antes de la VPN** (ciclo 1–2, score 92), porque el agente reporta como `app_enabled` los procesos ajenos que había en la máquina (shells, `grep`, `tail`, el editor) y el IF ve el día raro. No depende de D1, D5 ni 3d (la puerta no aplica con < 5 días). Es la misma limitación del guion largo sin VPN y la que `demo/README.md` pide evitar cerrando programas antes de grabar. `demo_exfil_local_control_vpn_eventos.txt`.
- Efecto colateral: el marcador `demo_exfil` en la línea de comandos hizo que el enforcement terminara también los shells que lanzaron la demo (por diseño del marcador; `demo/atacar.ps1` ya arma el nombre por partes para evitarlo). Al final: `python -m agent.main --revert` (acceso restaurado con `/remove:d`, overrides de país limpios), agente y API detenidos, sin denegaciones en `C:\PFI_DEMO\confidencial`.
