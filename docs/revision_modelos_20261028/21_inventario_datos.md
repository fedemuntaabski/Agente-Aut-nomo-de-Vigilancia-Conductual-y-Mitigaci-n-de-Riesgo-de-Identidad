# Inventario de datos para el `/goal` (F0, 2026-10-28)

Rama `analysis/metricas-reales` (desde `analysis/piloto-optc-controles`, `6f0b3e7`). Fuente de los SHA-256: `data/sandbox/20261028/f0/inventario_sha256.json` (`scripts/optc/inventario_datos.py`) [V]. Entorno: `pip freeze` en `data/sandbox/20261028/f0/pip_freeze.txt`; RAM total 15,9 GB, libre al inicio 9,0 GB (`f0/ram.txt`) [V]. Artefactos de producción: `data/sandbox/20261028/hash_goal_inicial.json`, idéntico a `20261028_hash_final.json` de la sesión anterior (`cmp` sin diferencias) [V].

## LANL 2015 (`data/Dataset/lanl/`)

| archivo | GB | SHA-256 (16) | uso |
|---|---|---|---|
| `auth.txt.gz` | 7,10 | `9c6b0cc261b0edd1` | F4b |
| `proc.txt.gz` | 2,20 | `af82f47ebf3ffc6d` | no se usa en F4b (el plan pide auth + redteam) |
| `redteam (1).txt.gz` | 0,00 (749 líneas) | `606635837c684ad1` | etiquetas F4b; el nombre trae " (1)" del navegador, se pasa por argumento |

Etiquetas (solo conteo, sin scores) [V]: 749 eventos, 104 usuarios, **días 2 a 30**. Usuario-días positivos por día: 2:4, 3:2, 6:4, 7:2, 8:1, 9:45, 10:1, 13:39, 14:22, 15:13, 16:14, 21:1, 22:2, 23:1, 27:19, 28:6, 29:2, 30:3. Con el split del plan (1-28 / 29-58), **HOLDOUT tiene 5 usuario-días positivos**: ver `11_protocolo.md` §3 para cómo se resuelve sin cambiar el split pedido. 92 usuarios son `U<n>@DOM1` y 12 eventos son de cuentas locales `U<n>@C<m>`.

## SEA (Schonlau) — ausente, F4c salteada

No está en `data/Dataset/sea/` y **no se descarga**: los comandos son reales (registro `acct` de UNIX), pero el masquerade se construyó insertando bloques de comandos de otros usuarios (1 % de inicio, 80 % de continuidad), sin licencia publicada. No cumple el criterio "100 % real" del autor. Detalle en `18c_sea.md`. Fuente: https://www.schonlau.net/intrusion.html [V].

## OpTC

| archivo (`data/Dataset/`) | GB | SHA-256 (16) | primer evento [V] |
|---|---|---|---|
| `Ecar_beningno/AIA-501-525.ecar-2019-11-15T03-10-00.546.json-001.gz` | 2,14 | `51d159612c870481` | 19/09 17:11 |
| `Ecar_beningno/AIA-501-525.ecar-2019-11-15T13-29-59.064.json.gz` | 4,24 | `6178105999faafe5` | 21/09 20:06 |
| `Ecar_beningno/AIA-501-525.ecar-2019-11-15T17-22-42.923.json-003.gz` | 4,26 | `31edcda78e1eae29` | 22/09 12:21 |
| `Ecar_beningno/drive-download-20261023T144038Z-1-002.zip` | 1,22 | `c4809f4db69d5826` | (ya extraído en el piloto) |
| `Ecar_evaluacion/AIA-501-525-20261023T141631Z-1-002.zip` | 1,68 | `02a26394e6809e0c` | (ídem) |
| `Ecar_evaluacion/AIA-501-525.ecar-last.json-001.gz` | 3,74 | `5b809a9ef27fe9bb` | 24/09 16:09 |
| `optc_ampliado/AIA-201-225-20261028T125025Z-1-001.zip` | 1,45 | `3541e8ce22acf305` | 25/09 09:04 |
| `optc_ampliado/AIA-201-225.ecar-2019-12-08T17-41-18.327.json-001.gz` | 2,70 | `1ae7f55e69a5abf8` | 24/09 09:59 |
| `optc_ampliado/AIA-201-225.ecar-last.json-002.gz` | 2,66 | `17e773ea52de34d8` | 24/09 20:49 |
| `optc_ampliado/AIA-351-375-20261028T124948Z-1-002.zip` | 0,81 | `f9e87474b32ee6c8` | 25/09 05:09 |
| `optc_ampliado/AIA-351-375-20261028T124948Z-1-003.zip` | 0,28 | `83fd0d101d801914` | 24/09 09:59 |
| `optc_ampliado/AIA-351-375-20261028T125038Z-1-001.zip` | 1,50 | `76d4d4e1ede566e5` | 25/09 09:04 |
| `optc_ampliado/AIA-351-375.ecar-2019-12-08T07-54-46.264.json-001.gz` | 4,11 | `7120f1ad068d92f4` | 24/09 10:23 |
| `optc_ampliado/AIA-401-425-20261028T124914Z-1-001.zip` | 1,32 | `8fe2fe8528df1bfe` | 25/09 02:54 |
| `optc_ampliado/AIA-401-425-20261028T125028Z-1-001.zip` | 1,48 | `dea65c684fc19d42` | 25/09 09:04 |
| `optc_ampliado/AIA-401-425.ecar-2019-12-08T07-35-11.579.json-002.gz` | 3,96 | `3af202a8ee3c4e07` | 24/09 09:59 |
| `optc_ampliado/AIA-51-75-20261028T124937Z-1-002.zip` | 0,42 | `e018a20fb2e902aa` | 24/09 09:59 |
| `optc_ampliado/AIA-51-75-20261028T124937Z-1-003.zip` | 0,69 | `a61a87a462b51d79` | 25/09 05:47 |
| `optc_ampliado/AIA-51-75.ecar-2019-12-08T15-24-26.681.json-001.gz` | 4,12 | `a745a642fed95ed8` | 24/09 11:03 |
| `optc_ampliado/AIA-651-675-20261028T124920Z-1-002.zip` | 1,03 | `6321db2ce2b88dc7` | 24/09 09:59 |
| `optc_ampliado/AIA-651-675-20261028T125032Z-1-001.zip` (2 miembros) | 1,45 | `3117da29efdc0ee1` | 25/09 09:08 y 25/09 09:04 |
| `optc_ampliado/AIA-651-675.ecar-last.json-001.gz` | 4,38 | `beebead1abcbb705` | 24/09 13:41 |

Horas en hora local de OpTC (UTC−4). Extracción por archivo a `data/sandbox/20261028/optc/` con `extraer_ecar_detalle.py` (el segundo miembro del zip 651-675-001 se extrajo aparte, porque `abrir()` lee solo el primer miembro). El rango de días y hosts que efectivamente trae cada archivo se completa en §"Cobertura extraída" cuando termine la extracción.

### Cobertura extraída

Fuente: `data/sandbox/20261028/f0/cobertura_optc.json` (eventos humanos que el agente emitiría, tras `extraer_ecar_detalle.py`) [V].

- Los 17 archivos/miembros nuevos cubren **125 hosts** (5 rangos × 25) **de forma continua del 24/09 09:59 al 25/09 14:38** (hora local). Ningún evento del 23/09 ni de 17-22/09.
- Los 11 hosts objetivo del plan (0201, 0205, 0402, 0419, 0660, 0355, 0051, 0069, 0203, 0351, 0358) tienen eventos el 24/09 y el 25/09.
- El segundo miembro del zip 651-675-001 (`ecar-2019-11-17T14-50-25.754`, 20 MB) no tiene eventos humanos.
- Consecuencia: hay datos para el **Día 2 y el Día 3** de esos hosts, pero sin días benignos previos ni Día 1. El split del plan (entrenamiento ≤ 22/09, DEV = 23/09) no se puede armar todavía.

### Lo que falta descargar (pedido al autor)

Los archivos nuevos empiezan todos el 24/09 o el 25/09. El split del plan (entrenar con benignos ≤ 22/09, DEV = Día 1, HOLDOUT = Días 2-3) necesita:

1. **Día 1, 23/09/2019** (carpeta de evaluación del 23/09 [I]) de **AIA-201-225, AIA-351-375, AIA-401-425, AIA-51-75 y AIA-651-675**. Ahí están los hosts del Día 1: 0201, 0205 (201-225), 0355 (351-375), 0402, 0419 (401-425), 0660 (651-675).
2. **Benignos 17-22/09/2019** (carpeta `benign` [I]) de esos mismos cinco rangos.
3. Después, para ampliar positivos (orden de `08_datasets_reales.md`): AIA-1-25 (0005, 0010), 101-125 (0104), 151-175 (0170), 251-275 (0255), 301-325 (0321), 451-475 (0462), 551-575 (0559), 601-625 (0609, 0618), 751-775 (0771), 801-825 (0811), 851-875 (0851, 0874), 951-975 (0955, 0974) y el DC, para 23-25/09 y 17-22/09.

Los nombres de rango siguen el patrón ya bajado (`AIA-51-75`, sin cero a la izquierda) [V]; los nombres de las carpetas de fecha del Drive no se pudieron verificar desde acá [I]: el README oficial (https://github.com/FiveDirections/OpTC-data) solo confirma `ecar/{benign,evaluation,short}`. Criterio para reconocer un archivo útil: el primer evento (`timestamp`) cae en 23/09 o en 17-22/09.
