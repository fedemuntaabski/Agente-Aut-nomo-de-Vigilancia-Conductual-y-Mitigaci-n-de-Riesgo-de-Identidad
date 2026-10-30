# LANL 2017 días 1-30: arranque en frío, Markov sobre procesos y reparto de α (cuarto `/goal`, 30/10)

Protocolo: `11d_`, enmienda 1, commiteada antes de medir (`6db93ac`). Sin red team: toda alerta cuenta como falso positivo. **Días 31-90 no se leyeron.** Son datos de desarrollo: nada de esto reemplaza a la pasada única de `37_`.

Extracción con orden: `scripts/lanl/extraer_wls_orden.py`, 30 de 30 días, 37.914.129 inicios de proceso de cuentas de usuario, 10.332 usuarios, sin errores, ~35 min con 4 procesos. Salida `data/sandbox/20261030/lanl_orden/`.

## 1. Arranque en frío [V]
`scripts/lanl/frio_lanl2017.py` → `data/sandbox/20261030/frio_lanl.json`. Usuarios con primer proceso en días 16-30, primeros 3 días activos: 710 usuarios, 1.235 usuario-días.

| regla | FPR [IC 95 %] | alertas | usuarios con alerta |
|---|---|---|---|
| A': ISO-host | 7,94 % [6,35; 9,66] | 98 | 86 |
| S: sorpresa, percentil ≥ 95 | **15,06 % [12,98; 17,38]** | 186 | 154 |
| C': A' o S | 17,57 % [15,11; 19,87] | 217 | 179 |

**Lectura fijada**: S queda fuera de 5 % ± 2 p.p.: la referencia es inestable. Los usuarios nuevos salen más "raros" que los que definieron la población; la sorpresa mide novedad frente al grupo, no riesgo. Confirma el descarte de `44_`.

## 2. Markov personal sobre procesos, exploratorio [V]
Mismo script. Perfil con ≥ 3 días, percentil contra días 1-15 (60.156 usuario-días), alerta con percentil ≥ 95, días 16-30: 8.788 usuarios, 91.396 usuario-días, **FPR 1,91 % [1,80; 2,00]**, 1.743 alertas, 116 por día. Conservador frente al 5 % nominal. Sin etiquetas no dice si detecta. Es la primera medición de esta señal en host.

## 3. Reparto de α, exploratorio [V]
`scripts/lanl/reparto_alfa.py` → `data/sandbox/20261030/reparto_alfa.json`. Calibra en días ≤ 20, verifica en 21-30 (75.025 usuario-días).

| α pedido | FPR con α/3 | FPR con reparto | `r_i` destino / proceso / ISO |
|---|---|---|---|
| 5 % | 2,70 % | 2,35 % | 0,58 / 0,87 / 0,94 |
| 1 % | 0,52 % | 0,53 % | 0,70 / 0,78 / 0,79 |

**No mejora**: el reparto no resuelve que el sistema alerte de menos, y a 5 % empeora. Los tres detectores se quedan cortos, no uno solo, así que redistribuir no agrega presupuesto: el conservadurismo viene de los empates enteros y del OR solapado (`37_`). Se descarta; α/3 se mantiene.
