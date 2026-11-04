# Datasets de red / SOC reales con positivos etiquetados (para matriz de confusión UEBA)

Criterio del autor: solo datos 100 % reales (sin laboratorio, testbed, simulación ni ataques inyectados) y licencias libres. Contexto: el sistema puntúa conexiones salientes por usuario/host (destino, puerto, proceso). Casi ningún dataset de netflow trae identidad de usuario ni proceso.

## UGR'16 (Univ. Granada, netflow de ISP)

### Takeaway
El tráfico de fondo es real de un ISP español, pero los positivos "fuertes" (DoS, port scan, botnet) son ataques inyectados por los autores en subredes añadidas; los positivos reales (spam, SSH scan, UDP scan) están etiquetados por detección de anomalías, y los propios autores advierten que no todos son ataques. Licencia del dataset no confirmada. Veredicto: **no vale** (positivos inyectados o heurísticos; licencia no confirmada; sin usuario ni proceso).

### Cited Findings
- Netflow de un ISP en España; calibración marzo-junio 2016, test julio-agosto 2016; el test contiene mayormente ataques generados sintéticamente o encontrados por detectores — [arXiv 2112.02080](https://arxiv.org/pdf/2112.02080)
- Ataques inyectados lanzados en entorno controlado (DoS de baja y alta tasa, port scanning, botnet) para no afectar el tráfico vivo del ISP; ataques reales observados: UDP port scan, SSH scan y campañas de spam — [arXiv 2112.02080](https://arxiv.org/pdf/2112.02080)
- Los ataques los corrió un red team en subredes víctima/atacante agregadas; "signature detection was used to label flows originating from these attacks"; los flujos reales se etiquetaron con detección de anomalías, y "not necessarily all of these correspond to real attacks"; etiquetas Normal/Attack/Background, solo en los CSV preprocesados; 236 GB comprimidos — [COMIDDS UGR16](https://fkie-cad.github.io/COMIDDS/content/datasets/ugr16)
- Spam es la clase de ataque con más flujos y representa solo el 1,96 % de los flujos de TEST — [arXiv 2112.02080](https://arxiv.org/pdf/2112.02080)
- Descripción secundaria: unos 130 días de flujos anonimizados, con tráfico de ataque inyectado en los últimos 30 días — [Hugging Face mirror](https://huggingface.co/datasets/mehedi107/ugr-16)
- El paper en castellano de UGR'16 se publica bajo CC BY-NC-ND 4.0; eso cubre el paper, no el dataset — [typeset UGR'16 paper](https://typeset.io/pdf/ugr-16-un-nuevo-conjunto-de-datos-para-la-evaluacion-de-ids-20qrt3aae2.pdf)
- Páginas semanales con flujos etiquetados por tipo (spam, SSH scan, UDP scan, botnet Neris) — [NESG UGR'16 semana](https://nesg.ugr.es/nesg-ugr16/august_week1.php)

### Inferences
- La botnet Neris en UGR'16 es tráfico reproducido/inyectado (Neris es un escenario de CTU-13), no una infección real del ISP. Inferencia, no verificada en el paper original.
- Para (e): netflow agregado por IP, sin usuario ni proceso. Solo se podría mapear IP origen a "host" y puntuar destinos y puertos. Esfuerzo (f) alto: ~236 GB, conversión a eventos y separación de las etiquetas inyectadas de las reales.
- Aunque se filtraran solo los positivos reales (spam/scan), su etiqueta viene de un detector de anomalías, no de verdad de campo. Es circular para evaluar otro detector de anomalías.

### Gaps
- La página principal nesg.ugr.es devolvió 403; no pude leer la licencia ni los términos de descarga del dataset. Hay que verificarlos a mano.
- Conteos exactos por clase de positivos reales vs inyectados: no los obtuve del paper original (Computers & Security 2018).

## MAWILab (trazas backbone MAWI)

### Takeaway
El tráfico es real (enlace de tránsito WIDE a su ISP upstream), pero las etiquetas son el consenso automático de detectores de anomalías no supervisados, no juicio humano. El uso está restringido a investigación. Además el proyecto dejó de mantenerse en diciembre de 2024. Veredicto: **no vale** como verdad de campo; **dudoso** solo como referencia secundaria.

### Cited Findings
- Las etiquetas salen de "an advanced graph-based methodology that compares and combines different and independent anomaly detectors"; la primera versión combina PCA, Gamma, Kullback-Leibler y transformada de Hough. La página solo exige citar el paper de CoNEXT 2010; no declara licencia. MAWILab no se mantiene más: las actualizaciones se detuvieron en diciembre de 2024 por caída de la calidad de los resultados — [MAWILab](https://www.flab.nii.ac.jp/mawilab/)
- El paper evalúa cuatro estrategias de combinación no supervisadas; la mejor es la basada en reducción de dimensionalidad. Los resultados sobre MAWI se publicaban a diario — [HAL ensl-00552071](https://hal.archives-ouvertes.fr/ensl-00552071)
- Guía WIDE: los datos que cumplen la guía "can be used for research without permission"; está "prohibited to use traffic data for other than research"; hay que cuidar la privacidad de los usuarios — [MAWI guideline](https://mawi.wide.ad.jp/mawi/guideline.txt)
- Samplepoint-F es el enlace de tránsito al ISP upstream (desde 2006-07-01); desde agosto de 2023 cubre dos enlaces (tránsito y BBIX) — [MAWI archive](https://mawi.wide.ad.jp/mawi/)
- La anonimización pasó de tcpdpriv a Crypto-PAn en agosto de 2015 — [MAWI FAQ](https://mawi.nezu.wide.ad.jp/mawi/faq.html)

### Inferences
- La restricción "solo investigación" no es una licencia libre estándar (no es CC/ODbL). Un PFI académico entra en el uso permitido, pero no cumple el criterio de "licencia libre" si este se interpreta en sentido estricto.
- (e): son trazas de backbone de 15 minutos diarios, sin usuario, proceso ni host interno estable. Encaje muy pobre con un perfil por usuario.

### Gaps
- No verifiqué las definiciones de las categorías anomalous/suspicious/notice/benign en la fuente primaria (la página no las lista).

## Kyoto 2006+ (honeypots, Univ. Kyoto)

### Takeaway
El tráfico es real, capturado por honeypots y un servidor legítimo. Las etiquetas vienen de software de detección (IDS, antivirus y una herramienta más), no de analistas. La página de descarga no declara licencia. Veredicto: **no vale** (sin licencia explícita; etiqueta por herramientas; tráfico entrante a honeypots, opuesto al perfil saliente por usuario).

### Cited Findings
- La versión nueva cubre del 1 de noviembre de 2006 al 31 de diciembre de 2015, "Based on new IDS detection result", con IPs saneadas y extracción de sesiones con Bro 2.4; la página no declara licencia ni términos — [Kyoto data](http://www.takakura.com/Kyoto_data/)
- Kyoto 2006+ es "a publicly available honeypot data set which contains real network traffic" (nov 2006 a ago 2009) — [Survey NIDS datasets, arXiv 1903.02460](https://arxiv.org/pdf/1903.02460)
- El tráfico malicioso se etiquetó con tres herramientas (IDS de red, antivirus y otra); al depender de software y reglas existentes, las anomalías podrían estar subestimadas — [NeurIPS 2022 supplement](https://papers.neurips.cc/paper_files/paper/2022/file/d3bcbcb2a7b0b4716bf24ce4b2ea8d60-Supplemental-Datasets_and_Benchmarks.pdf)
- Los conteos de features no coinciden entre fuentes: 14 convencionales ([NeurIPS supplement](https://papers.neurips.cc/paper_files/paper/2022/file/d3bcbcb2a7b0b4716bf24ce4b2ea8d60-Supplemental-Datasets_and_Benchmarks.pdf)); 14 más 10 adicionales ([Review KDD/NSL/Kyoto](https://aseestant.ceon.rs/index.php/vtg/article/view/16670)); 24 features ([arXiv 2502.06688](https://arxiv.org/pdf/2502.06688))

### Inferences
- Un honeypot no tiene usuarios legítimos: casi todo lo que le llega es malicioso por definición. No sirve para estimar falsos positivos sobre conducta normal de un usuario.

### Gaps
- No confirmé en fuente primaria qué herramientas concretas generaron las etiquetas (se suele citar Symantec, ClamAV y Ashula, pero no lo verifiqué).
- Licencia: no la encontré en ninguna parte.

## Splunk Boss of the SOC (BOTS v1/v2/v3)

### Takeaway
BOTSv3 es CC0-1.0 (licencia ideal), pero el entorno es una empresa ficticia (Frothly) montada para un CTF, con ataques escenificados. Además las "etiquetas" son preguntas y respuestas del CTF, no una etiqueta por evento. Veredicto: **no vale** (laboratorio/escenificado).

### Cited Findings
- BOTSv3: licencia CC0-1.0. Splunk dice que los datos provienen de "actual computer security incidents, or from realistic lab recreations of security incidents", sin aclarar cuál aplica — [GitHub splunk/botsv3](https://github.com/splunk/botsv3)
- Escenario: la analista Alice Bluebird en Frothly, empresa ficticia de insumos para cerveza casera; CTF blue team. En v2, según TryHackMe, había unos pocos sistemas de laboratorio conectados a internet con Universal Forwarder, Stream, Palo Alto y Suricata — [TryHackMe BOTS room](https://tryhackme.com/room/splunk2gcd5); [Splunk blog BOTS 2.0](https://www.splunk.com/en_us/blog/security/boss-of-the-soc-2-0-dataset-questions-and-answers-open-sourced-and-ready-for-download)
- Repos v1/v2/v3 bajo github.com/splunk — [GitHub splunk/botsv2](https://github.com/splunk/botsv2)

### Inferences
- Una empresa ficticia con una narrativa de atacante (por ejemplo el grupo "Taedonggang" de v3) es por construcción una recreación de laboratorio, aunque tenga tráfico real de internet de fondo. Bajo el criterio estricto queda descartado.
- (e): BOTS sí trae Sysmon/WinEventLog con usuario, proceso y conexiones (el mejor encaje técnico de esta lista), pero no cumple el criterio de realidad.

### Gaps
- No verifiqué la licencia de botsv1 ni botsv2 (solo v3 = CC0).

## Stratosphere / CTU (CTU-13, IoT-23)

### Takeaway
Ambos son malware real ejecutado a propósito en equipos controlados: VMs Windows XP puenteadas a la red universitaria (CTU-13) y Raspberry Pi en el Stratosphere Lab (IoT-23). Las etiquetas se asignan porque se sabe qué máquina se infectó. Veredicto: **no vale** (infección inducida, equivalente a inyectado). IoT-23 es CC BY 4.0; CTU-13 no declara licencia.

### Cited Findings
- CTU-13: capturado en la CTU (República Checa) en 2011; "On each scenario we executed a specific malware"; etiquetado manual; etiquetas Background/Botnet/C&C/Normal; el pcap completo no se publica por privacidad; la página no declara licencia — [Stratosphere CTU-13](https://www.stratosphereips.org/datasets-ctu13)
- La red infectada eran VMs Windows XP SP2, cada una puenteada a la red de la universidad; la etiqueta botnet se asigna a todo flujo desde o hacia máquinas infectadas conocidas, y normal a las máquinas controladas conocidas — [COMIDDS CTU-13](https://fkie-cad.github.io/COMIDDS/content/datasets/ctu_13); [MCFP escenario 31](https://mcfp.felk.cvut.cz/publicDatasets/CTU-Malware-Capture-Botnet-31/README.html)
- IoT-23: capturado en el Stratosphere Laboratory; el malware se ejecutó en una Raspberry Pi; el benigno viene de tres dispositivos reales (Philips Hue, Amazon Echo, cerradura Somfy) en red controlada con internet sin restricción; etiquetado manual con reglas y el script Flaber — [Stratosphere IoT-23](https://www.stratosphereips.org/datasets-iot23)
- IoT-23 está bajo "Creative Commons Attribution 4.0 International" — [Zenodo 4743746](https://zenodo.org/records/4743746)

### Inferences
- El tráfico de red es "real" (malware real hablando con C&C reales en internet), pero la infección la provocan los investigadores en un entorno controlado. Bajo el criterio del autor (sin laboratorio ni ataques inyectados) se descarta.
- El background de CTU-13 sí es tráfico real de la universidad, pero está sin etiquetar (Background), así que no aporta negativos confiables.

### Gaps
- Licencia formal de CTU-13: no encontrada.

## SOC con triage de analistas, alertas reales, phishing, exfiltración DNS

### Takeaway
No encontré ningún dataset público de alertas SOC reales con disposición de analista aparte de Microsoft GUIDE. El candidato real más fuerte es CESNET/Warden (alertas reales de ~30 detectores en 5 organizaciones, CC BY 4.0), pero no trae etiquetas de analista: todo es "alerta", sin falsos positivos marcados. SALAD es derivado de CIC-IDS2017/UNSW-NB15 (laboratorio). Veredicto: CESNET **dudoso** (real y libre, pero sin negativos ni etiqueta de verdad); SALAD **no vale**.

### Cited Findings
- CESNET (Zenodo 4683701): CC BY 4.0; "almost 8 million alerts" en 7 días (2021-01-11 a 2021-01-17); de "nearly 30 detection systems" (análisis de comportamiento de red, honeypots, IDS) en 5 organizaciones: una red nacional de investigación y educación, dos universidades, un proveedor de ciberseguridad y un ISP; la página no menciona etiquetas de analista — [Zenodo 4683701](https://zenodo.org/record/4683701)
- IPs anonimizadas con Crypto-PAn y otros identificadores removidos — [Zenodo 4683701](https://zenodo.org/record/4683701)
- Versión previa SABU (marzo 2019): ~12 millones de alertas IDEA en una semana, categorizadas con la eCSIRT.net Incident Taxonomy; el artículo de Data in Brief es CC BY, pero la licencia del dato en Mendeley aparece vacía — [PMC7701952](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7701952/); [Mendeley p6tym3fghz](https://data.mendeley.com/datasets/p6tym3fghz)
- SALAD: 2.778.424 alertas SOC derivadas de CIC-IDS2017 y UNSW-NB15, con decisiones de triage y mapeo ATT&CK — [KMITL SALAD](https://dspace.kmitl.ac.th/handle/123456789/20648); [Zenodo 18912306](https://zenodo.org/records/18912306)
- Un survey de 2026 sobre triage de alertas afirma que ningún dataset público cubre del todo la evaluación de priorización con etiquetas reales de disposición de analista; cita SABU y AIT-ADS como lo más cercano en formato (sin disposición) y SELID como etiquetado por analistas pero privado — [arXiv 2605.08316](https://arxiv.org/pdf/2605.08316) (dato del snippet del buscador; no pude leer el PDF directamente)
- CORTEX describe trazas de SOC empresarial con resultados de triage (actionable, benign positive, false positive), pero no encontré evidencia de que se hayan publicado — [arXiv 2510.00311](https://arxiv.org/pdf/2510.00311)
- Zia Data Labs SOC Events: sintético y con restricciones comerciales (prohibida la redistribución) — [HF Zia SocEvents200M](https://huggingface.co/datasets/Zia-Data-Labs/SocEvents200M)
- Críticas a CIC-IDS2017: errores de etiquetado y de captura (paquetes desordenados y duplicados, ataques sin etiquetar) — [HAL 03775466](https://hal.archives-ouvertes.fr/hal-03775466); los resultados en datasets sintéticos no transfieren a datos no vistos — [arXiv 2104.09029](https://arxiv.org/pdf/2104.09029); UNSW-NB15 se describe como simulado — [arXiv 2401.16843](https://arxiv.org/pdf/2401.16843)

### Inferences
- AIT-ADS proviene de los AIT log datasets (testbed con ataques escenificados): por construcción no cumple el criterio. Inferencia; no lo verifiqué en esta pasada.
- CESNET sirve a lo sumo como "lista de IPs y puertos maliciosos reales observados" para validar si un destino saliente es malicioso, no como matriz de confusión: no trae negativos ni FP etiquetados, y no tiene usuario ni proceso. Esfuerzo (f) medio-alto.
- No busqué datasets específicos de exfiltración DNS reales. Los conocidos (por ejemplo CIC-Bell-DNS-EXF-2021) son de laboratorio CIC; no lo verifiqué aquí.

### Gaps
- No encontré ningún dataset público de phishing o incidentes reales con etiquetas por evento de red utilizable.
- No verifiqué AIT-ADS ni datasets de exfiltración DNS en fuente primaria.

## Portales de datos abiertos / CERT (data.gov, datos.gob.ar, CERT.ar, INCIBE, CISA KEV, VCDB)

### Takeaway
Ninguno publica datos a nivel de evento de red o host usables como etiquetas. INCIBE y CERT.ar solo publican cifras anuales agregadas. VCDB tiene incidentes públicos codificados en VERIS (nivel incidente, sin logs). CISA KEV es un catálogo de vulnerabilidades, no de incidentes. Veredicto: **no vale** para matriz de confusión.

### Cited Findings
- INCIBE-CERT publica balances anuales agregados (por ejemplo 118.820 incidentes en 2022) como notas de prensa o PDF, no como datasets por incidente — [INCIBE balance 2022](https://www.incibe.es/incibe/sala-de-prensa/incibe-gestiono-mas-115000-incidentes-ciberseguridad-durante-2022-9-mas); [Balance 2021 PDF](https://www.incibe.es:443/sites/default/files/paginas/que-hacemos/balance_ciberseguridad_2021_incibe.pdf)
- CERT.ar aparece citado con cifras agregadas en prensa; no encontré un portal de datos asociado — [Cronista](https://www.cronista.com/infotechnology/mundo-cio/el-gobierno-reconoce-que-se-duplicaron-los-intentos-de-hackeos-y-robo-de-datos-quienes-estan-en-peligro)
- VCDB: repositorio abierto de incidentes reportados públicamente en formato VERIS (JSON en GitHub) — [GitHub vz-risk/VCDB](https://github.com/vz-risk/vcdb); licencia CC BY-SA 4.0 según un listado de terceros, no verificada en el repo oficial — [ThreatQ marketplace](https://marketplace.threatq.com/details/veris-vcdb)

### Inferences
- VCDB es real y probablemente libre, pero describe incidentes a nivel de narrativa (actor, acción, activo), sin conexiones ni eventos de host. No se puede cruzar con un score por evento o por día.
- CISA KEV: por conocimiento general es una lista de CVEs explotados (sin incidentes ni logs); no lo verifiqué en esta pasada.

### Gaps
- No revisé directamente datos.gob.ar, datos.gob.es ni data.gov; la búsqueda no devolvió datasets de incidentes en ellos.
- No confirmé la licencia de VCDB en el repo oficial.

## Resumen de veredictos (síntesis)

| Dataset | Real | Etiqueta positivos | Licencia | Usuario/proceso | Veredicto |
|---|---|---|---|---|---|
| UGR'16 | fondo real; ataques fuertes inyectados | firmas (inyectados) / detector de anomalías (reales) | no confirmada | no | no vale |
| MAWILab | sí (backbone) | consenso de detectores | solo investigación (guía WIDE) | no | no vale / dudoso |
| Kyoto 2006+ | sí (honeypot) | IDS + AV + herramienta | no declarada | no | no vale |
| BOTS v1-v3 | escenificado (empresa ficticia) | Q&A de CTF | v3 CC0 | sí | no vale |
| CTU-13 | malware inducido en VMs | manual por host infectado | no declarada | no | no vale |
| IoT-23 | malware inducido en lab | manual por reglas | CC BY 4.0 | no | no vale |
| CESNET Warden 2021 | sí (5 orgs) | salidas de detectores, sin analista | CC BY 4.0 | no | dudoso |
| SALAD | derivado de CIC/UNSW (lab) | derivada | n/d | no | no vale |
| VCDB / CERT / INCIBE | sí (nivel incidente) | reporte público | CC BY-SA (no verificada) | no | no vale |
