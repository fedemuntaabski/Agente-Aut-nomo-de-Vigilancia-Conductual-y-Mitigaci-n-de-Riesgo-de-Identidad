# GUIDE: dataset real de incidentes etiquetados por analistas (31/10)

Ficha sin medición. Datos descargados, sin analizar. Fuente: Freitas et al., *AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security* ([arXiv 2407.09017](https://arxiv.org/abs/2407.09017)). [V] = dicho por el paper, no comprobado en el archivo. Página del dataset: [Kaggle](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction).

## Cita obligatoria (texto de la página de Kaggle, 31/10)
- Siempre: Scott Freitas, Jovan Kalajdjieski, Amir Gharib y Robert McCann. "AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security." *Companion Proceedings of the ACM on Web Conference 2025*, pp. 191-200 (2025). DOI [10.1145/3701716.3715209](https://doi.org/10.1145/3701716.3715209).
- Solo si se usan las etiquetas de priorización o el benchmark de ranking de colas: Scott Freitas, Amir Gharib y Maayan Magenheim. "Adaptive Incident Prioritization for Security Operations at Scale." arXiv (2026). Kaggle deja el identificador sin completar; probable [arXiv 2607.16963](https://arxiv.org/pdf/2607.16963) [I]. Este plan no usa esas etiquetas.

## Licencia y archivos (31/10)
**CDLA-Permissive-2.0**, confirmada en Kaggle por el autor [V]. Permite usar, modificar y compartir los datos. Si se comparten, hay que incluir el texto de la licencia. Los resultados (métricas, modelos, conclusiones) no tienen restricciones (cláusula 3.1), y se entregan sin garantía. **Apta para el proyecto final.** Igual se cita y los datos no se suben al repo.

En `data/Dataset/guide/` (gitignorado) [V]:

| archivo | tamaño | uso |
|---|---|---|
| `GUIDE_Train.csv` | 2,43 GB | DEV: se explora y se elige |
| `GUIDE_Test.csv` | 1,09 GB | pasada única; columna extra `Usage`. **Hasta F3 solo se leyó el encabezado** |
| `GUIDE_Test_Queue_Rankings.csv` | 136 KB | `OrgId`, `IncidentId`, `QueueRank`; no se usa |

Columnas de `Train` verificadas contra el encabezado: `OrgId`, `IncidentId`, `AlertId`, `Timestamp`, `DetectorId`, `Category`, `MitreTechniques`, `IncidentGrade`, `AccountObjectId` y `DeviceId` existen. `IncidentGrade` y el reparto de etiquetas no se miraron en `Test`.

## Qué es
| aspecto | dato |
|---|---|
| Origen | telemetría real de clientes de Microsoft [V] |
| Tamaño | ~1 M de incidentes, 1,6 M de alertas, 13 M de evidencias, 33 tipos de entidad [V] |
| Cobertura | 6.100 organizaciones, 2 semanas según el paper, 9.100 detectores, 441 técnicas MITRE [V]. En Train hay fechas de noviembre de 2023 a junio de 2024, con 98,6 % de los pares en junio (`60_`) |
| Etiquetas | TP, BP o FP por incidente, puestas por analistas de los clientes [V] |
| Reparto de referencia | 19 % TP, 35 % FP, 46 % BP en producción; no es la cifra propia de GUIDE [V] |
| Anonimización | valores sensibles seudonimizados; ruido agregado a los timestamps [V] |
| Licencia | CDLA-Permissive-2.0, confirmada [V]. Se cita, no se redistribuye |
| Partición | 70/30, estratificada por etiqueta, `OrgId` y `DetectorId` [V] |

## Contra las reglas del autor
| regla | ¿cumple? | matiz |
|---|---|---|
| Real, no sintético ni de laboratorio | sí | alertas e incidentes de organizaciones reales |
| Licencia apta para el proyecto final | sí | CDLA-Permissive-2.0 |
| Etiquetado | sí | juicio de analista, no prueba forense |
| Sirve para los casos de uso | **parcial** | no entrena modelos; sirve para la capa de alerta |

## Qué no se puede hacer
- **Entrenar ISO o Markov:** son alertas de otro producto y, hasta donde dice el paper, no hay actividad normal.
- **Armar línea base por usuario:** dos semanas, solo con alertas y timestamps con ruido.
- **Transferir cifras al agente:** las señales de entrada son las de Defender, no las del agente.

## Qué sí se puede hacer
Responder con etiquetas reales: **¿acumular señales por cuenta separa mejor que mirar cada alerta suelta?** Es el mecanismo de la novedad decaída (V4), lo único que en `48_` §4 mejoró sin pagar en otro lado, sin confirmación. GUIDE_Test da una pasada nueva para ese mecanismo, no para los detectores. El método está en `55_`, F3.

Se puede afirmar, si pasa: "acumular señales por cuenta mejora el orden de incidentes en datos reales de otro producto". No se puede afirmar: que el sistema detecte en el agente.

## Sesgos a declarar
- Selección: solo incidentes graduados por analistas; la mayoría de las alertas no se actúa [V].
- BP sin definición uniforme entre SOC [V]: se reporta como negativo y excluido.
- Incidentes ya correlados por el producto de origen: parte de la acumulación ya está hecha.
- La partición corta historias de una cuenta: el conteo por entidad queda subestimado [I].
- Timestamps con ruido: la semivida se aplica en días, no en minutos [I].

## Otros candidatos revisados el 31/10
| dataset | veredicto |
|---|---|
| BETH | atacantes reales en honeypots, ~5 h, sin usuarios reales; licencia no verificada: no |
| RBA (Wiefling) | sintetizado a partir de datos reales, CC BY 4.0: excluido |
| 989 cuentas comprometidas (Barracuda, arXiv 2007.14030) | real; no se encontraron datos publicados |
| CERT | sintético: excluido |

No apareció ningún dataset público de host, real y con compromisos etiquetados. Coincide con `24_` y con [un survey de 2020](https://arxiv.org/pdf/2005.12433).
