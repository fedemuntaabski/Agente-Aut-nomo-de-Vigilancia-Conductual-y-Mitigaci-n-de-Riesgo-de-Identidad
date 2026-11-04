# Datasets reales de comportamiento host/usuario con positivos etiquetados (insider, masquerade, cuentas comprometidas)

Criterio estricto aplicado: "real" = datos de producción de usuarios reales sin manipulación; cualquier positivo inyectado (bloques de otro usuario insertados), simulado, reclutado en laboratorio, ejercicio/CTF/competencia gamificada o sintetizado se marca como tal. Ya excluidos por el autor: CERT Insider Threat (sintético), DARPA OpTC (ejercicio), LANL 2015 (una sola intrusión simulada de red team).

## Microsoft GUIDE (Kaggle "Microsoft Security Incident Prediction")

### Takeaway
Es el único candidato con datos de producción reales y positivos etiquetados por humanos (analistas SOC de clientes), con licencia permisiva CDLA-2.0; pero su unidad es alerta/incidente de Defender XDR con evidencia hasheada, no eventos crudos de host, así que el encaje con los features del UEBA es bajo. Veredicto: **dudoso** (vale como dataset real de triage, no como fuente de eventos para este pipeline).

### Cited Findings
- Paper: Freitas, Kalajdjieski, Gharib, McCann, "AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security" (arXiv 2407.09017, v4 26-nov-2024) — [arXiv](https://arxiv.org/abs/2407.09017)
- Cita textual: "We introduce GUIDE, the largest publicly available collection of real-world cybersecurity incidents under the permissive CDLA-2.0 license" (Sec. 1.1) — [arXiv HTML v4](https://arxiv.org/html/2407.09017v4)
- Tamaño: más de 13M piezas de evidencia sobre 33 tipos de entidad, 1,6M alertas y 1M incidentes; 6,1k organizaciones, 9,1k DetectorIds, 441 técnicas MITRE ATT&CK; derivado de "Region 2" — [arXiv HTML v4](https://arxiv.org/html/2407.09017v4)
- Etiquetas: cada incidente está "annotated with ground-truth triage labels by customer security analysts" (Sec. 7.2); el Apéndice B las describe como basadas en "historical customer responses". Clases: TruePositive / BenignPositive / FalsePositive; además ~26k alertas con etiquetas de acción de remediación tomada por el cliente — [arXiv HTML v4](https://arxiv.org/html/2407.09017v4)
- Proporciones (datos regionales de entrenamiento, no necesariamente el split público exacto): ~19% TP, ~35% FP, ~46% BP — [arXiv HTML v4](https://arxiv.org/html/2407.09017v4)
- Campos de evidencia incluyen DeviceName, Sha256, IpAddress, AccountUpn, FileName (Tabla 4) — [arXiv HTML v4](https://arxiv.org/html/2407.09017v4)
- Privacidad: valores sensibles "pseudo-anonymized using SHA1 hashing", luego reemplazados por IDs aleatorios, y timestamps con ruido agregado (Apéndice C) — [arXiv HTML v4](https://arxiv.org/html/2407.09017v4)
- Acceso: split 70% train / 30% test en CSV en Kaggle — [Kaggle](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction); referenciado desde [arXiv](https://arxiv.org/pdf/2407.09017)

### Inferences
- (a) Real de producción (telemetría de clientes Defender XDR); el paper lo llama "real-world" pero no dice literalmente "production customers".
- (b) Positivos = veredicto de triage de analistas humanos del cliente, no inyectados. Son la mejor "ground truth humana" de esta lista. Pero el positivo es "la alerta/incidente era verdadera", no "el usuario se comportó anómalamente": mide un detector de alertas, no un perfil conductual.
- (c) CDLA-2.0 según el paper; muy probablemente CDLA-Permissive-2.0 (la única CDLA "2.0" publicada es la Permissive), pero no pude leer el campo de licencia de la página Kaggle.
- (d) Público con cuenta Kaggle (no competencia).
- (e) Encaje bajo: no hay secuencia de eventos de host (procesos/archivos/red por usuario por día) sino evidencias asociadas a alertas ya disparadas; ruido en timestamps y IDs aleatorizados dificultan reconstruir líneas de tiempo por usuario.
- (f) Esfuerzo alto: habría que redefinir la unidad de scoring (incidente en vez de usuario-día) y reentrenar todo; rompe el contrato del evento.

### Gaps
- Texto exacto del campo de licencia en Kaggle (WebFetch devolvió solo el título de la página).
- Conteos exactos por clase en el split público.

## LANL "Unified Host and Network Data Set" (2017)

### Takeaway
Real (red empresarial LANL, ~90 días, logs Windows + NetFlow), CC0, pero sin ninguna etiqueta, red team ni compromisos conocidos documentados. Sirve solo como datos normales/no etiquetados. Veredicto para matriz de confusión: **no vale**.

### Cited Findings
- ~90 días de eventos; host events = logs de eventos Windows de la mayoría de las computadoras Windows de LANL (auth 4624/4625/4768/4769, procesos 4688/4689, lock/unlock); network events = NetFlow de routers internos — [LANL csr](https://csr.lanl.gov/data/2017/)
- Licencia: CC0 (dedicación a dominio público); desidentificado; la descarga pide email y uso previsto; pide citar Turcotte, Kent, Hash (2018) — [LANL csr](https://csr.lanl.gov/data/2017/)
- El capítulo/paper no menciona red team, compromisos, etiquetas ni ground truth ("subset of network flow and computer events collected from the LANL enterprise network over the course of approximately 90 days") — [arXiv 1708.07518](https://ar5iv.arxiv.org/html/1708.07518)

### Inferences
- (a) Real de producción. (b) Sin positivos. (c) CC0. (d) Público con registro liviano (email). (e) Encaje alto en features (auth + procesos Windows), cero en etiquetas. (f) Bajo-medio para usarlo como baseline normal o FPR; imposible para TPR.
- Un paper de OpTC ([arXiv 2103.03080](https://arxiv.org/pdf/2103.03080.pdf)) dice que "los datos LANL" reflejan actividad de red team: esto aplica al dataset LANL 2015, no al 2017 según la página oficial. Tratar como confusión entre datasets.

### Gaps
- Conteo de hosts/usuarios (solo en figuras del paper, no en texto).

## Schonlau et al. — Masquerading User Data (Unix, 50 usuarios)

### Takeaway
Comandos reales de usuarios reales, pero los masqueraders son bloques de comandos de OTROS usuarios reales insertados artificialmente: **real-pero-inyectado**. Sin licencia explícita. Veredicto: **no vale** como positivos reales (dudoso como benchmark histórico).

### Cited Findings
- 50 archivos (uno por usuario), 15.000 comandos cada uno, capturados con `acct`; primeros 5.000 limpios (train), 10.000 restantes = 100 bloques de 100 comandos (test) "seeded with masquerading users" de usuarios fuera de los 50; un bloque arranca masquerade con prob. 1%, y sigue con prob. 80%; "About 5% of the test data contain masquerades"; ubicaciones en `masquerade_summary.txt` (100×50) — [schonlau.net](http://www.schonlau.net/intrusion.html)
- Sin licencia ni términos de uso en la página; remite al artículo de Statistical Science o contactar al autor — [schonlau.net](http://www.schonlau.net/intrusion.html)
- Paper original: Schonlau et al., "Computer Intrusion: Detecting Masquerades", Statistical Science 16(1), 2001 — [Project Euclid](https://projecteuclid.org/journals/statistical-science/volume-16/issue-1/Computer-Intrusion-Detecting-Masquerades/10.1214/ss/998929476.pdf)
- Crítica de Ben Salem & Stolfo: "the most significant weakness of this dataset is the lack of real masquerader data... No command sequences were issued by attackers. Masquerade attacks were simulated by randomly inserting excerpts of command sequence from one user into the command sequences issued by another user. This practically turned the masquerade attack detection exercise into an author identification exercise." También: sin argumentos, sin timestamps — [Ben Salem & Stolfo, CSET 2011](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf)

### Inferences
- (a) real; (b) positivos inyectados (~5% de bloques), no ataques; (c) sin licencia explícita (uso académico de facto); (d) público sin registro; (e) encaje muy bajo (solo nombres de comandos Unix, sin timestamps, sin archivos/red); (f) alto.

### Gaps
- Licencia formal inexistente/no encontrada.

## Greenberg (Calgary, 168 usuarios csh) y Purdue (Lane & Brodley)

### Takeaway
Greenberg: trazas reales de 168 usuarios, sin masqueraders; cualquier evaluación de masquerade con él inserta trazas de otros usuarios (inyección). Copyright con permiso escrito. Purdue: no pude verificar detalles. Veredicto: **no vale**.

### Cited Findings
- Greenberg (1988): datos de línea de comandos de 168 usuarios de csh en cuatro grupos (55 programadores novatos, 36 experimentados, 52 científicos de la computación, 25 no programadores) — [UCalgary repositorio](https://ucalgary.scholaris.ca/items/fa341302-c8c9-47e5-9e7d-4417d6628885/full); [Readme Greenberg](https://saul.cpsc.ucalgary.ca/pmwiki.php/HCIResources/UnixDataReadme)
- Derechos: copyright de Saul Greenberg; trazas solo con permiso escrito (según el readme indexado) — [Readme Greenberg](https://saul.cpsc.ucalgary.ca/pmwiki.php/HCIResources/UnixDataReadme)
- Lane & Brodley: muestran diferenciar al usuario perfilado de "alternative users" con datos de comandos (es decir, los "otros" son otros usuarios legítimos) — [Lane & Brodley](https://typeset.io/pdf/temporal-sequence-learning-and-data-reduction-for-anomaly-rfaan8wdal.pdf)
- Ambos (Purdue y Greenberg) se usan como benchmarks públicos de masquerade en literatura reciente — [IEEE Access 2020 (DOAJ)](https://doaj.org/article/7220e803de454ce5a9a208c83b30d991)

### Inferences
- En ambos casos el "positivo" es otro usuario legítimo, no un atacante: misma objeción que Schonlau.

### Gaps
- Número de usuarios y licencia del dataset Purdue: no verificados.

## RUU ("Are You You?", Columbia, Ben Salem & Stolfo)

### Takeaway
Usuarios normales reales en Windows, pero los masqueraders fueron estudiantes de Computer Science de Columbia reclutados en un ejercicio capture-the-flag con guion narrativo, en una "IDS Lab Computer", 15 minutos. **Reclutado en laboratorio / ejercicio**. Veredicto: **no vale** bajo el criterio estricto.

### Cited Findings
- "The data collection tasks consisted of gathering computer usage data belonging to a large homogeneous set of normal users, and simulating masquerader attacks in a capture-the-flag exercise... This exercise served two goals: (1) collecting simulated masquerader data..."; dataset >10 GB — [Ben Salem & Stolfo, CSET 2011](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf)
- Escenario: "the masquerader gets an opportunity to access a coworker's computer during a 15-minute lunch break"; tres escenarios (malicioso, benigno, neutral); entorno "IDS Lab Computer", tiempo 15 min (Tabla I); "selected subjects who were all students at the Computer Science department of Columbia University"; el paper reconoce "it is hard for an innocent student to act as a masquerader" — [Ben Salem & Stolfo, CSET 2011](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf)
- Cifras de participantes discrepan: 18 normales y 40 masqueraders según slides CSET 2011 ([slides](https://static.usenix.org/events/cset11/tech/slides/salem.pdf)); una encuesta dice 34 usuarios normales ([arXiv 1805.01612](https://arxiv.org/pdf/1805.01612)).
- Eventos host: sistema de archivos, procesos, registro, carga de DLLs, GUI — [arXiv 1805.01612](https://arxiv.org/pdf/1805.01612)

### Inferences
- (e) encaje de features alto (Windows: archivos + procesos), pero los positivos son actuación guionada de 15 min. (d) Históricamente se distribuía bajo pedido a los autores; no encontré licencia ni landing page vigente.

### Gaps
- Licencia y disponibilidad actual: no encontradas.
- No confundir con WUIL (Camiña et al.), cuyos ataques se generaron con scripts batch por niveles de habilidad (sintético) — [arXiv 1805.01612](https://arxiv.org/pdf/1805.01612)

## TWOS (The Wolf of SUTD)

### Takeaway
Competencia gamificada de 5 días con 24 estudiantes; masqueraders y "traidores" son jugadores dentro del juego. **Ejercicio/gamificado**. Veredicto: **no vale**.

### Cited Findings
- "collected during a gamified competition that was devised in order to obtain realistic instances of malicious insider threat"; seis equipos de cuatro estudiantes, 5 días; fuentes: mouse, teclado, procesos, filesystem, tráfico de red, emails, login/logout; 320 h de participación, 18 h de datos masquerader y "at least two instances of traitor data" — [Harilal et al. 2018, JoWUA 9(1):54-85 (registro)](https://repository.urosario.edu.co/handle/10336/22495); [Minciencias](https://kujane.minciencias.gov.co/Record/EDOCUR2_bd43090b8dd802f4f36e348b60e2f506)
- Se declara de acceso público para investigación — [registro Rosario](https://repository.urosario.edu.co/items/9c0fd6c8-3eba-4453-ad29-cf4e90f944c0/full)

### Inferences
- Encaje de features alto (procesos, archivos, red), pero positivos de juego. Con solo ~2 instancias de traidor, inútil estadísticamente para matriz de confusión aun si se aceptara.

### Gaps
- Licencia exacta y URL de descarga vigente: no encontradas.

## Balabit Mouse Dynamics Challenge

### Takeaway
Sesiones reales de administradores en escritorio remoto, pero las sesiones "ilegales" son datos de otros usuarios mezclados artificialmente; sin LICENSE. **Real-pero-inyectado** y fuera de dominio (solo mouse). Veredicto: **no vale**.

### Cited Findings
- 10 usuarios; datos de "authenticated remote sessions that have not been hijacked"; en test "data from other users are artificially mixed into the test data"; los usuarios hacían tareas administrativas similares, así que lo "ilegal" no es malicioso; `public_labels.csv` etiqueta legal/ilegal solo la parte pública del test; métrica AUC — [GitHub balabit](https://github.com/balabit/Mouse-Dynamics-Challenge)
- Sin archivo LICENSE; solo pide citar Fülöp, Kovács, Kurics, Windhager-Pokol (2016) — [GitHub balabit](https://github.com/balabit/Mouse-Dynamics-Challenge)

### Inferences
- Uso fuera de la competencia: técnicamente público en GitHub, pero sin licencia = todos los derechos reservados por defecto; uso académico con cita es la práctica de facto.

### Gaps
- Etiquetas de la parte privada del test no publicadas (según la página).

## Enron email corpus

### Takeaway
Correo real (~150 usuarios, mayormente alta gerencia) publicado por la FERC; no trae etiquetas de fraude/insider. Las listas de "persons of interest" (POI) son construcciones de terceros (curso Udacity, papers) sobre registros financieros, y a nivel persona, no evento. Veredicto: **no vale** (dudoso como mucho para un ejercicio de grafo de comunicación).

### Cited Findings
- Preparado por el proyecto CALO; ~150 usuarios, mayormente senior management; hecho público por la FERC durante su investigación; pide sensibilidad con la privacidad; sin licencia explícita en la página CMU — [CMU (mirror)](https://scriptagc.wasmer.app/https_www_cs_cmu_edu/~enron); [Academic Torrents](https://academictorrents.com/details/4697a6e1e7841602651b087d84f904d43590d4ff)
- Problemas de integridad y mensajes eliminados por pedido de empleados — [Academic Torrents](https://academictorrents.com/details/4697a6e1e7841602651b087d84f904d43590d4ff)
- Etiquetas POI identificadas por los autores de un paper usando registros financieros y email (no parte del release CMU) — [arXiv 2001.10374](https://arxiv.org/pdf/2001.10374v1.pdf)
- Comentario crítico sobre su obsolescencia — [EDRM 2025](https://edrm.net/2025/08/still-on-dial-up-why-its-time-to-retire-the-enron-email-corpus/)

### Inferences
- Fuera de dominio (email, no eventos de host/nube colaborativa); positivos a nivel persona (≈ decenas), sin fecha de "inicio del comportamiento malicioso" → no hay matriz por usuario-día.

### Gaps
- Licencia formal: no existe/no encontrada (dominio público de facto por publicación FERC, no verificado).

## CLUE-LDS (AIT, Nextcloud de Huemer Group)

### Takeaway
100% real de producción, CC BY 4.0, >5.000 usuarios, ~5 años, pero sin ningún positivo: "only normal user behavior". El hijacking que proponen se simula intercambiando pares de usuarios (inyección). Veredicto: **no vale** para TPR real; **vale** como datos normales para FPR.

### Cited Findings
- Licencia CC BY 4.0; logs "from real users" de un servicio de almacenamiento en la nube; "comprises only normal user behavior"; >5.000 usuarios; 2017-07-07 a 2022-09-29 (1.910 días); las herramientas de GitHub simulan account hijacking intercambiando pares de usuarios — [Zenodo 7119953](https://zenodo.org/record/7119953)
- Recolectado en entorno productivo, "no known attacks"; pseudónimos consistentes; 49 tipos de evento — [COMIDDS](https://fkie-cad.github.io/COMIDDS/content/datasets/clue_lds)
- El repo de scripts ait-aecid/clue-lds es GPL-3.0 (licencia del código, no del dataset) — [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Fait-aecid%2Fclue-lds)
- Existe una versión v2 en Zenodo (marzo 2026) aparecida en la búsqueda, contenido no verificado — [Zenodo 18861762](https://zenodo.org/records/18861762)

### Inferences
- Encaje alto (ya es la fuente del proyecto). Positivos por swap de usuarios = mismo patrón que Schonlau/Balabit (inyección).

### Gaps
- Si la v2 (2026) agrega etiquetas: no verificado (la URL apareció en resultados, no confirmé que sea CLUE-LDS).

## Otros: RBA login dataset (Wiefling et al., Telenor Digital)

### Takeaway
El estudio se basó en 31,3M intentos de login reales de 3,3M usuarios, y la columna "Is Account Takeover" proviene del equipo de respuesta a incidentes; pero el dataset publicado es **sintetizado** ("totally artificial"). Veredicto: **no vale** bajo criterio estricto (dudoso si se acepta datos sintéticos que preservan distribuciones).

### Cited Findings
- 3,3M usuarios y 31,3M intentos de login en más de un año, servicio online con Telenor Digital — [arXiv 2206.15139](https://arxiv.org/pdf/2206.15139.pdf); [DAS Gießen](https://das.uni-giessen.de/news/2022-06-30-tops-paper)
- "Synthesized login feature data"; valores "totally artificial"; "All the other data was randomly generated while maintaining logical relations and timely order between the features"; IP/UA generados desde datos públicos, RTT asignados al azar por geolocalización — [GitHub das-group/rba-dataset](https://github.com/das-group/rba-dataset)
- "Is Account Takeover" = "identified as account takeover by incident response team of the online service"; "Is Attack IP" = IP hallada en un dataset de atacantes conocidos (no nombrado) — [GitHub das-group/rba-dataset](https://github.com/das-group/rba-dataset)
- Licencia CC BY 4.0; Zenodo v1.0.0 (30-jun-2022), zip de 1,1 GB — [GitHub](https://github.com/das-group/rba-dataset); [Zenodo 6782156](https://zenodo.org/record/6782156)

### Inferences
- (e) Encaje parcial: solo eventos de autenticación web (IP, ASN, UA, país, RTT), no host. (f) Medio: un detector de login aislado, no el score híbrido del proyecto.

### Gaps
- Cantidad de positivos ATO en el dataset sintético: no indicada en la página.
- No encontré datasets públicos de compromisos reales de cuentas de Wikipedia/proyectos OSS con eventos de host; no hubo tiempo para búsqueda dedicada (fuera del presupuesto de ~15 llamadas).

## Resumen de veredictos

### Takeaway
Ningún dataset público encontrado combina (1) eventos de host/nube colaborativa reales de producción con (2) positivos insider/masquerade/ATO reales confirmados por humanos. GUIDE es el único con positivos reales confirmados por analistas, pero a nivel alerta. El resto: sin etiquetas (LANL 2017, CLUE-LDS), inyectados (Schonlau, Greenberg/Purdue, Balabit), laboratorio/ejercicio (RUU, TWOS), sintetizado (RBA) o fuera de dominio (Enron).

### Cited Findings
- Los propios creadores de RUU justifican su CTF por "the absence of a real-world data set for the study of masquerade attacks", atribuyéndolo a que las organizaciones no divulgan incidentes insider (citan que 72% se manejan internamente sin acción legal, CERT 2010) — [Ben Salem & Stolfo, CSET 2011](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf)

| Dataset | (a) Real | (b) Positivos | (c) Licencia | (d) Acceso | (e) Encaje | (g) Veredicto |
|---|---|---|---|---|---|---|
| GUIDE | Sí, producción | Sí, triage de analistas de clientes (TP/BP/FP) | CDLA-2.0 (paper) | Kaggle público | Bajo (alertas) | Dudoso |
| LANL 2017 | Sí | No | CC0 | Público con email | Alto features / 0 labels | No vale (solo FPR) |
| Schonlau | Sí | Inyectados (~5% bloques) | Ninguna | Público | Muy bajo | No vale |
| Greenberg / Purdue | Sí | Ninguno / otros usuarios | Copyright, permiso escrito / ? | Bajo pedido / ? | Muy bajo | No vale |
| RUU | Normales reales | CTF, estudiantes, 15 min | No hallada | Bajo pedido (no verificado) | Alto | No vale |
| TWOS | Competencia | Juego (18 h masq., ≥2 traidores) | No hallada | "Público" | Alto | No vale |
| Balabit | Sí | Inyectados | Sin LICENSE | GitHub | Nulo (mouse) | No vale |
| Enron | Sí | POI de terceros, nivel persona | Sin licencia formal | Público | Nulo (email) | No vale |
| CLUE-LDS | Sí | No (swap = inyección) | CC BY 4.0 | Zenodo | Alto | No vale (solo FPR) |
| RBA Wiefling | Sintetizado | ATO por IR, sobre datos sintéticos | CC BY 4.0 | Zenodo/GitHub | Parcial (login) | No vale |

### Inferences
- Para el PFI, la matriz de confusión honesta con datos reales solo permite medir FPR (LANL 2017, CLUE-LDS); el TPR exige declarar explícitamente positivos inyectados o de ejercicio como limitación.

### Gaps
- Licencia exacta mostrada en Kaggle para GUIDE; disponibilidad/licencia vigente de RUU y TWOS.
