# 2. Paquete de la ronda 3 (generado el 07/12, 21:28–21:31)

| paso | comando | resultado |
|---|---|---|
| muestra | `python scripts/revision/h_muestra.py --out data/sandbox/20261209/h` | H1 77 · H2 150 (bajo 125, medio 25) = 227 casos de 24 usuarios; los pesos de H2 reconstruyen 3.287 de 3.287; ningún día ya etiquetado |
| fichas | `python scripts/etiquetado/fichas.py --dir data/sandbox/20261209/h/analista --casos casos.csv --salida fichas` | 227 fichas (sin columnas prohibidas) |
| paquete | `python scripts/revision/f_paquete_ciego.py --dir data/sandbox/20261209/h/analista --destino C:/Users/FEDE/Desktop/Etiquetado_ronda3/entrega_1 --entrega 1 --ronda 3` | `revision.html` (1,1 MB), `LEEME.md`, `criterios.md`, `planilla_ronda3.csv`, `fichas/`; zip `entrega_1.zip` (600 KB) |
| prueba de punta a punta | `node scripts/revision/f_prueba_html.cjs frontend <revision.html> <salida.csv>` (jsdom, salida fuera del paquete) | carga, aviso de incompleto, criterios, filtro de pendientes, export de las 227 filas, reimportación en página limpia |

Cambio en el empaquetador: `--ronda` (por defecto 2, así las entregas anteriores se regeneran igual). El HTML descargaba `planilla_ronda2_entrega1.csv` mientras el LEEME pedía `..._entrega_1.csv`; ahora los dos dicen `planilla_ronda3_entrega_1.csv`.

```
90b949ea167a34320d6a05cae654089c19349d04fca5267200a7d74744414229 *data/sandbox/20261209/h/analista/casos.csv
9b468a61f7d6cf187b755e9b5530b3c66ade11b0d6afd1d147fe7ef41bef76eb *data/sandbox/20261209/h/analista/clave_h.csv
e51361b3a2bef1ad01639181ef25af42a0ce0a7915deb9e1f6fbb7716a445d10 *C:/Users/FEDE/Desktop/Etiquetado_ronda3/entrega_1.zip
```

`clave_h.csv` queda **sellada** hasta el commit de congelado de la planilla.

## Cuando vuelva la planilla

la analista devuelve `planilla_ronda3_entrega_1.csv` y se deja en `C:\Users\FEDE\Desktop\Etiquetado_ronda3\entrega_1\`.

1. `python scripts/revision/h_analisis.py congelar --planilla <ruta>` (no lee la clave).
2. Commit "Congelar etiquetas ronda 3 (sha256 …)".
3. `python scripts/revision/h_analisis.py analizar`: verifica los dos sha, abre la clave y escribe `reports/evaluacion_comparticion/`.
