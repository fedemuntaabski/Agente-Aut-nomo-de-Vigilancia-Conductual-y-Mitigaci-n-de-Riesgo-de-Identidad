"""Genera el documento Word de metodología y resultados de Fase 6 (score híbrido
de confianza) a partir de los artefactos guardados por Fase6_score_hibrido.ipynb.
No reejecuta el pipeline de modelos, solo lee los CSV/parquet/json ya calculados.
"""
import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.shared import Pt

import _score_common as sc

DOC_PATH = sc.OUTPUT_REPORT_DIR / "metodologia_score_hibrido.docx"


def add_dataframe_table(doc: Document, df: pd.DataFrame) -> None:
    table = doc.add_table(rows=1, cols=len(df.columns))
    table.style = "Light Grid Accent 1"
    for cell, col in zip(table.rows[0].cells, df.columns):
        cell.text = str(col)
    for _, row in df.iterrows():
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = f"{value:.2f}" if isinstance(value, float) else str(value)


def build_introduccion(doc: Document) -> None:
    doc.add_heading("1. Introducción", level=1)
    doc.add_paragraph(
        "Esta fase combina los scores de Isolation Forest (Fase 4) y LSTM Autoencoder "
        "(Fase 5) en un único score híbrido de confianza por usuario y día, con "
        "decaimiento temporal exponencial y un esquema de umbrales configurable para "
        "el dashboard de mitigación de riesgo de identidad."
    )
    doc.add_paragraph(
        "Cobertura de partida (confirmada en la auditoría previa, tabla_cobertura.csv): "
        "234 usuarios cuentan con score de ambos modelos (cobertura completa); 674 "
        "usuarios (57 'valid' sin secuencia LSTM completa + 617 de baja actividad) "
        "cuentan solo con Isolation Forest (cobertura parcial, marcada explícitamente "
        "con la columna cobertura='parcial'); 12 cuentas de servicio y 4.469 usuarios "
        "con uidType='ipaddress' quedan fuera de alcance de esta fase."
    )


def build_normalizacion(doc: Document, resumen_norm: pd.DataFrame) -> None:
    doc.add_heading("2. Normalización a percentil de riesgo", level=1)
    doc.add_paragraph(
        "La columna cruda de Isolation Forest (decision_function, donde valores más "
        "altos significan MENOS riesgo) se renombró a decision_function_raw. "
        "risk_score queda reservado al valor normalizado e invertido (percentil "
        "empírico 0-100, mayor valor = mayor riesgo), calculado contra la "
        "distribución de train de cada modelo respectivamente, sin asumir "
        "distribución normal (rank-based, no Min-Max) por la cola extrema del error "
        "de reconstrucción del LSTM."
    )
    add_dataframe_table(doc, resumen_norm)


def build_combinacion(doc: Document, resumen_metodos: pd.DataFrame, ejemplo: pd.DataFrame) -> None:
    doc.add_heading("3. Método de combinación elegido y por qué", level=1)
    doc.add_paragraph(
        "Para los 234 usuarios con cobertura completa se compararon tres métodos de "
        "combinación día a día entre el risk_score diario de Isolation Forest y el "
        "risk_score agregado por usuario del LSTM:"
    )
    doc.add_paragraph("Promedio ponderado: 0.5*risk_iso + 0.5*risk_lstm", style="List Bullet")
    doc.add_paragraph("Máximo: max(risk_iso, risk_lstm)", style="List Bullet")
    doc.add_paragraph("Ruido-OR: 100*(1-(1-p_iso)*(1-p_lstm)), tratando risk/100 como pseudo-probabilidad", style="List Bullet")
    doc.add_paragraph(
        "El agregado LSTM por usuario inicialmente se probó como el máximo de los "
        "risk_score por secuencia, pero se detectó un sesgo de orden estadístico: "
        "al ser risk_score aproximadamente uniforme(0,100) por construcción, el "
        "máximo de N secuencias tiene esperanza 100*N/(N+1), saturando cerca de 100 "
        "con solo unas pocas decenas de secuencias, independientemente del riesgo "
        "real (usuarios con 1 a 9.885 secuencias observadas). Se corrigió agregando "
        "el error crudo de reconstrucción por usuario (media) y normalizando a "
        "percentil una sola vez, contra la media-por-usuario de los usuarios de "
        "train del split LSTM (partición ya hecha por uid en Fase 5)."
    )
    doc.add_paragraph("Comparación de los 3 métodos sobre los 234 usuarios (día-nivel, pre-decaimiento):")
    add_dataframe_table(doc, resumen_metodos)
    doc.add_paragraph(
        "Se eligió el promedio ponderado (w_iso=0.5) porque ninguno de los dos "
        "modelos domina en poder discriminativo (separación anómalos/normales "
        "similar en ambos, ver sección 2), y porque máximo y ruido-OR heredan la "
        "sensibilidad de cualquiera de los dos componentes por sí solo (ver "
        "pct_mayor_90 más alto en la tabla), sin evidencia de que esa sensibilidad "
        "extra sea señal real. El promedio es además el estándar de ensamble más "
        "simple de justificar. El peso w_iso queda configurable."
    )
    doc.add_paragraph(
        "Asimetría de granularidad: el score de Isolation Forest se calcula por día; el "
        "score de LSTM (lstm_risk_user) es un valor agregado fijo por usuario, ya que el "
        "modelo trabaja sobre secuencias de eventos (ventanas de 50 eventos consecutivos) "
        "y no sobre el calendario. Esto implica que, para los usuarios de cobertura "
        "completa, toda la variación día a día del score híbrido proviene del componente "
        "de Isolation Forest, mientras que el componente LSTM actúa como un piso de "
        "comportamiento agregado, constante por usuario: aporta señal de comportamiento "
        "sostenido de más largo plazo, no reactividad diaria."
    )
    doc.add_paragraph("Ejemplos concretos de usuarios (día de referencia; features en unidades originales, no z-score):")
    add_dataframe_table(doc, ejemplo)


def build_decaimiento(doc: Document, gap_calibracion: pd.DataFrame, ejemplos_decay: pd.DataFrame) -> None:
    doc.add_heading("4. Decaimiento temporal exponencial", level=1)
    doc.add_paragraph(
        "El score de un usuario en el día t no depende solo de la observación de "
        "ese día, sino que arrastra el historial reciente con un peso que decae "
        "exponencialmente con el tiempo real transcurrido (no con el número de "
        "eventos, para tolerar huecos irregulares de actividad):"
    )
    formula = doc.add_paragraph()
    formula.add_run("w_t = 1 - 0.5 ** (delta_dias / vida_media)\n").font.name = "Consolas"
    formula.add_run("score_t = w_t * score_evento_actual + (1 - w_t) * score_(t-1)").font.name = "Consolas"
    doc.add_paragraph(
        "Si delta_dias == vida_media, w_t=0.5 (equivale al alpha fijo clásico de un "
        "solo paso). Tras un período de inactividad largo, w_t tiende a 1 y el "
        "historial deja de pesar — el score reacciona por completo a la nueva "
        "observación, evitando que una anomalía vieja siga influyendo indefinidamente."
    )
    doc.add_paragraph(
        "La vida_media se calibró con el gap mediano real entre días de actividad "
        "consecutivos por usuario (no un valor arbitrario):"
    )
    add_dataframe_table(doc, gap_calibracion)
    doc.add_paragraph(
        "Se probó sensibilidad con vida_media de 1, 3 y 7 días sobre un usuario con "
        "anomalía puntual y otro con patrón sostenido. Con 1 día el score reacciona "
        "casi de inmediato y pierde memoria en 1-2 días; con 7 días una anomalía "
        "puntual tarda una semana en atenuarse, arriesgando falsos positivos "
        "sostenidos. Se eligió vida_media=3 días (el valor empírico real) como "
        "balance entre reactividad y estabilidad."
    )
    doc.add_paragraph(
        "Limitación de cobertura: el decaimiento solo tiene efecto cuando hay más de un "
        "día de actividad registrado por usuario. Según gap_calibracion.csv, 416 de 908 "
        "usuarios (45,8%) cumplen esa condición; para el 54,2% restante, "
        "score_t = score_evento_actual de forma trivial, sin historial previo sobre el "
        "cual decaer. Es consecuencia directa de la distribución de actividad long-tail "
        "ya documentada en Fase 1 (muchos usuarios con un único día de actividad "
        "observado), y queda como línea de trabajo futuro evaluar un tratamiento "
        "distinto para estos usuarios de un solo día."
    )
    doc.add_paragraph("Serie de ejemplo (score pre y post decaimiento) para los tres usuarios evaluados:")
    add_dataframe_table(doc, ejemplos_decay)


def build_umbrales(
    doc: Document,
    nivel_counts: pd.DataFrame,
    config: dict,
    piso_comparacion: pd.DataFrame,
    nivel_por_cobertura: pd.DataFrame,
) -> None:
    doc.add_heading("5. Esquema de umbrales propuesto", level=1)
    doc.add_paragraph(
        "El score híbrido final (0-100) se traduce a un nivel_sugerido mediante "
        "umbrales configurables, para que el dashboard pueda ajustar qué rango "
        "dispara qué acción:"
    )
    umbrales_df = pd.DataFrame(
        [(nivel, rango[0], rango[1]) for nivel, rango in config["umbrales"].items()],
        columns=["nivel_sugerido", "limite_inferior", "limite_superior"],
    )
    add_dataframe_table(doc, umbrales_df)
    doc.add_paragraph("Acciones sugeridas por nivel (a implementar en el dashboard, fuera de alcance de esta fase):")
    doc.add_paragraph("bajo: sin acción, comportamiento dentro de lo esperado.", style="List Bullet")
    doc.add_paragraph("medio: registro para revisión periódica, sin alerta activa.", style="List Bullet")
    doc.add_paragraph("alto: alerta al equipo de seguridad, revisión manual.", style="List Bullet")
    doc.add_paragraph("crítico: alerta inmediata + restricción de permisos preventiva hasta revisión.", style="List Bullet")

    regla_piso = config["regla_piso"]
    doc.add_paragraph(
        "Regla de piso: el promedio ponderado usado para combinar Isolation Forest y "
        "LSTM diluye sistemáticamente los casos donde uno solo de los dos modelos ya "
        "cruzó su propio umbral de anomalía (el promedio de dos variables "
        "~uniformes(0,100) es triangular, mucho más concentrado al centro que "
        f"cualquiera de las dos por separado). Regla aplicada: {regla_piso['condicion']}"
        f" ⇒ nivel_sugerido no puede quedar por debajo de \"{regla_piso['nivel_minimo']}\", "
        "sin importar el valor numérico del promedio. risk_score_hibrido (el score "
        "numérico) no se modifica, solo la función que lo traduce a nivel. Comparación "
        "antes/después, desglosada por qué regla disparó el cambio:"
    )
    add_dataframe_table(doc, piso_comparacion)

    doc.add_paragraph("Distribución de filas por nivel sobre el dataset final (908 usuarios, día-nivel, con regla de piso aplicada):")
    add_dataframe_table(doc, nivel_counts)
    doc.add_paragraph(
        "Formato de salida para el dashboard: uid, timestamp, risk_score_hibrido, "
        "cobertura (completa/parcial), nivel_sugerido — "
        "data/processed/score_hibrido/score_hibrido_final.parquet (+ .csv)."
    )

    doc.add_heading("5.1 Limitación: comparabilidad de umbrales entre grupos de cobertura", level=2)
    doc.add_paragraph(
        "Los usuarios de cobertura parcial (674) reciben el risk_score crudo de "
        "Isolation Forest (percentil empírico, aproximadamente uniforme por "
        "construcción), mientras que los de cobertura completa (234) reciben el "
        "promedio ponderado, comprimido hacia el centro. Bajo el mismo esquema de "
        "umbrales, esto puede generar una tasa estructuralmente mayor de niveles "
        "alto/crítico en cobertura parcial, sin que refleje necesariamente mayor "
        "riesgo real. Desglose por cobertura, antes y después de la regla de piso:"
    )
    add_dataframe_table(doc, nivel_por_cobertura)
    doc.add_paragraph(
        "El desbalance se confirma con los datos: incluso después de aplicar la regla "
        "de piso (que reduce parcialmente la dilución en cobertura completa), la tasa "
        "de alto+crítico es de 6,33% en cobertura completa contra 23,56% en cobertura "
        "parcial (~3,7x mayor). No se rediseña el esquema de umbrales en esta fase; "
        "queda señalado como línea de trabajo futuro — por ejemplo, umbrales "
        "específicos por grupo de cobertura, o una normalización adicional que iguale "
        "las distribuciones de fondo antes de aplicar un único esquema."
    )


def main() -> None:
    resumen_norm = pd.read_csv(sc.OUTPUT_REPORT_DIR / "resumen_normalizacion_full.csv")
    resumen_metodos = pd.read_csv(sc.OUTPUT_REPORT_DIR / "resumen_metodos_combinacion.csv")
    ejemplo = pd.read_csv(sc.OUTPUT_REPORT_DIR / "ejemplo_usuarios_paso_a.csv")
    gap_calibracion = pd.read_csv(sc.OUTPUT_REPORT_DIR / "gap_calibracion.csv")
    ejemplos_decay = pd.read_csv(sc.OUTPUT_REPORT_DIR / "ejemplos_decaimiento.csv")
    nivel_counts = pd.read_csv(sc.OUTPUT_REPORT_DIR / "nivel_sugerido_counts.csv")
    piso_comparacion = pd.read_csv(sc.OUTPUT_REPORT_DIR / "piso_comparacion.csv")
    nivel_por_cobertura = pd.read_csv(sc.OUTPUT_REPORT_DIR / "nivel_sugerido_por_cobertura.csv")
    with open(sc.OUTPUT_MODEL_DIR / "config_score_hibrido.json", encoding="utf-8") as f:
        config = json.load(f)

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)

    doc.add_heading("Fase 6 — Score híbrido de confianza", level=0)

    build_introduccion(doc)
    build_normalizacion(doc, resumen_norm)
    build_combinacion(doc, resumen_metodos, ejemplo)
    build_decaimiento(doc, gap_calibracion, ejemplos_decay)
    build_umbrales(doc, nivel_counts, config, piso_comparacion, nivel_por_cobertura)

    sc.OUTPUT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(DOC_PATH)
    print(f"Documento guardado en {DOC_PATH}")


if __name__ == "__main__":
    main()
