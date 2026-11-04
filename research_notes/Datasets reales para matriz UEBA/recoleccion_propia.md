# Recolección propia, datos de empresa y datasets reales etiquetados para una matriz de confusión UEBA

## 1. Metodologías para etiquetar anomalías reales sin inyección

### Takeaway
La literatura no tiene un protocolo estándar. Las tres vías usadas con datos reales son: (a) etiquetas de un equipo de respuesta a incidentes o analistas (incidentes confirmados), (b) feedback del propio usuario o administrador del tipo "¿fuiste vos?" / "confirmar comprometido", y (c) anomalía detectada y después investigada a mano. Con (b) y (c) hay que reportar el acuerdo entre anotadores (Cohen's kappa) y declarar el sesgo: solo se etiqueta lo que el sistema u otro detector ya marcó.

### Cited Findings
- Dos surveys sostienen que no hay un dataset real, completo y público para insider threat. La mayoría de los estudios usa CMU CERT, que es sintético. — [Yuan & Wu 2020, arXiv 2005.12433](https://arxiv.org/pdf/2005.12433)
- Esa escasez se explica en parte porque las organizaciones casi nunca divulgan brechas, por la responsabilidad legal y el impacto en su valor de mercado. — [Salem & Stolfo, USENIX CSET'11](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf) (según el snippet del buscador; no pude extraer el texto del PDF)
- Un trabajo de Dalhousie propone partir de muestreo aleatorio, tipos de comportamiento malicioso conocidos, o detección de anomalías seguida de investigación manual, para armar el primer conjunto de usuarios maliciosos y normales confirmados. Recalca que etiquetar es costoso y requiere personal calificado. — [web.cs.dal.ca wtmc2021](https://web.cs.dal.ca/~lcd/pubs/wtmc2021.pdf)
- Las etiquetas de incidentes reales con mayor autoridad vienen de un equipo de IR. En el dataset RBA de Wiefling, "Is Account Takeover" se define como un login "identificado como account takeover por el equipo de respuesta a incidentes del servicio online", y "Is Attack IP" como una IP encontrada en un dataset de atacantes conocidos. — [das-group/rba-dataset README](https://www.github.com/das-group/rba-dataset)
- Microsoft Entra ID Protection usa feedback humano como etiqueta. "Confirm compromised" marca un sign-in como verdadero positivo y "Confirm safe" como benigno. Microsoft dice que esa información alimenta sus sistemas de ML para reducir falsos positivos, y que el feedback se procesa offline. — [Microsoft Learn: risk feedback](https://learn.microsoft.com/entra/id-protection/howto-identity-protection-risk-feedback)
- Microsoft GUIDE (Copilot for Security) usa como ground truth etiquetas de triage que ponen los analistas de seguridad de los clientes. Advierte un sesgo: no todos los tipos de incidente y alerta son calificados por analistas. — [arXiv 2407.09017](https://arxiv.org/pdf/2407.09017)
- Sandia toma las etiquetas de analistas como ground truth, pero declara explícitamente que suponer que los analistas siempre aciertan puede no ser cierto en la práctica. — [OSTI 1410144](https://www.osti.gov/servlets/purl/1410144)
- Un ejemplo de reporte de acuerdo entre anotadores: en SIR-Bench, 5 ingenieros de seguridad con 3–8 años de experiencia en IR etiquetaron el ground truth, con 94,2 % de acuerdo en decisiones de triage (κ = 0,87). — [arXiv 2604.12040](https://arxiv.org/pdf/2604.12040) (paper de 2026; solo vi el snippet)
- En un estudio de campo, 12 empleados de un SOC clasificaron alarmas reales y el 83 % de sus decisiones coincidió con el ground truth. Eso muestra que la etiqueta de un analista individual tiene error. — [arXiv 2604.22001 vía emergentmind](https://www.emergentmind.com/papers/2604.22001) (solo snippet)
- Freeman et al. (LinkedIn, NDSS 2016) validaron su clasificador de logins con datos reales de login de LinkedIn más ataques simulados: AUC 0,96 usando 2 features (IP y user agent) y 6 meses de historia. Según la charla de Enigma, el sistema funciona sin datos etiquetados de ATO y mejora si se los agrega. — [LinkedIn Engineering](https://engineering.linkedin.com/data/publications/resources/2016/who-are-you--a-statistical-approach-to-reinforcing-authenticatio); [USENIX Enigma 2016](https://usenix.org/conference/enigma2016/conference-program/presentation/freeman)
- Sommer & Paxson (IEEE S&P 2010) critican que la evaluación de detectores de anomalías se limite a medir la capacidad de detectar desvíos del perfil normal, y piden entender qué hace el sistema. — [slides vía sambuz](https://api.sambuz.com/doc/outside-the-closed-world-on-using-machine-learning-for-ppt-presentation-687007)
- Navarro, Huet & Rossi (2022) señalan que la calidad del ground truth de los datasets de detección de anomalías en red casi nunca se cuestiona, y clasifican los datasets según el tipo y la extensión de ese ground truth. — [arXiv 2211.10129](https://ar5iv.labs.arxiv.org/html/2211.10129)

### Inferences
- Un protocolo aplicable al PFI, armado a partir de lo anterior:
  1. El agente captura de forma pasiva a voluntarios reales.
  2. Cada alerta (nivel ≥ medio) se le muestra al usuario titular con la pregunta "¿fuiste vos? / ¿era esperable?".
  3. Dos anotadores independientes (por ejemplo, el autor y un tercero) clasifican cada evento con un codebook escrito antes de mirar los scores.
  4. Se reporta Cohen's kappa y los desacuerdos se resuelven por adjudicación.
  5. Se audita una muestra aleatoria de eventos *no* alertados para estimar falsos negativos. Sin este paso, el recall no se puede estimar, porque solo se etiqueta lo que el sistema marcó (sesgo de verificación).
- La etiqueta "positivo" que sale de este protocolo significa "conducta anómala real confirmada por el titular o el analista". No significa "ataque". En un grupo chico de voluntarios lo más probable es que casi no haya ataques reales, así que la matriz mediría la detección de *anomalías reales* (uso inusual pero legítimo), no de ATO. Esto hay que decirlo explícitamente.
- Los tickets de helpdesk y los registros de incidentes solo existen si hay una organización real (sección 4).

### Gaps
- No encontré un paper que aplique el protocolo "¿fuiste vos?" sobre telemetría de host Windows (filesystem/procesos) con kappa reportado. Los ejemplos de feedback de usuario son de login o identidad (Entra, LinkedIn).
- No pude leer el texto completo de Freeman et al. (el host de NDSS falló), así que no confirmé cómo obtuvieron etiquetas reales de cuentas comprometidas en LinkedIn.
- Las cifras de kappa en SOC salen de papers de 2026 que solo vi en snippets.

## 2. Tamaño de muestra e intervalos de confianza con pocos positivos

### Takeaway
Con pocos positivos, precision y recall deben reportarse con intervalos de Wilson o Clopper-Pearson (exacto), nunca con Wald. Aun con detección perfecta, 10 positivos dan un IC 95 % de recall con piso de aproximadamente 0,72, y 30 positivos lo suben a aproximadamente 0,89. Si no hay fallos, la "regla de tres" acota la tasa en 3/n.

### Cited Findings
- Con 0 éxitos, el intervalo de Wilson es [0, χ²/(n+χ²)], es decir 3,841/(n+3,841) al 95 %. Por eso sigue siendo usable en proporciones de 0 o 1. Su derivación se apoya en teoría normal de muestras grandes. La comparación de referencia entre métodos de intervalo es Brown, Cai & DasGupta (2001). — [arXiv 2109.12464](https://arxiv.org/pdf/2109.12464)
- Con sensibilidad observada de 1, el intervalo de Wald colapsa a ancho cero y el de Wilson no. — [MetricGate](https://metricgate.com/calculator/diagnostic-test-accuracy)
- Con n muy chico (menos de ~5), Wilson puede no alcanzar la cobertura nominal, y a veces se prefiere Clopper-Pearson. — [MetricGate (JA)](https://metricgate.com/docs/ja/wilson-score-interval/) (fuente secundaria)
- Ejemplo publicado: una categoría de "anomaly detection" con 7 muestras y puntaje perfecto 1,000 tuvo un IC de Wilson de [0,646, 1,000]. — [arXiv 2509.13047](https://arxiv.org/pdf/2509.13047)
- Regla de tres: con 0 eventos en n ensayos, el límite superior al 95 % es ≈ 3/n. Se deriva del límite exacto unilateral de Clopper-Pearson. Para 97 %, 99 % y 99,5 % de confianza los numeradores son 3,51, 4,61 y 5,3. — [Wikipedia: Rule of three](https://en.wikipedia.com/wiki/Rule_of_three_(medicine)); [Tuyl et al. 2009](https://econpapers.repec.org/RePEc:bla:istatr:v:77:y:2009:i:2:p:266-275)
- Para elegir umbrales de reglas, Auto-Test usa la cota inferior de Wilson, con el argumento de que subestimar la confianza es más seguro. — [arXiv 2504.10762](https://arxiv.org/pdf/2504.10762)

### Inferences
- Cálculo propio con la fórmula de Wilson para p̂ = 1, donde la cota inferior es n/(n+z²) y z² = 3,841:
  - n = 5 → [0,566, 1]
  - n = 10 → [0,722, 1]
  - n = 20 → [0,839, 1]
  - n = 30 → [0,886, 1]
  - n = 50 → [0,929, 1]
- Para FPR sobre negativos, la regla de tres sirve si no hubo falsos positivos. Con 0 FP en 1000 días-usuario benignos, FPR ≤ 0,3 % al 95 %.
- Lo más honesto es reportar la matriz con cuentas absolutas (TP/FP/FN/TN), cada métrica con su IC de Wilson o Clopper-Pearson, y una frase explícita: "con n positivos, el recall no se puede distinguir de X".
- Un objetivo razonable para un PFI sería ≥ 20–30 positivos confirmados para que el intervalo sea informativo. Es una inferencia propia: no hay un mínimo canónico.

### Gaps
- No encontré un estándar de la comunidad de seguridad que fije un mínimo de positivos para reportar precision/recall.
- No verifiqué el texto original de Brown, Cai & DasGupta (2001); lo cito a través de arXiv 2109.12464.

## 3. Ética y consentimiento para telemetría de host de voluntarios (Argentina)

### Takeaway
Según la Ley 25.326, art. 5, tratar datos personales sin consentimiento libre, expreso e informado (por escrito o medio equiparable) es ilícito. El Decreto 1558/01 exige que la información previa se adapte al nivel de la persona. La disociación (que impide vincular los datos con una persona determinada o determinable) puede eximir del consentimiento para investigación, pero la telemetría de host con nombres de archivos, procesos y destinos de red es difícil de disociar. Por eso lo recomendable es pedir consentimiento escrito y pasar por el comité de ética o la cátedra.

### Cited Findings
- Art. 5 inc. 1, Ley 25.326: el tratamiento es ilícito si el titular no dio su consentimiento libre, expreso e informado, que debe constar por escrito o por otro medio equiparable. — [Ley 25.326 (InfoLEG/argentina.gob.ar)](https://www.argentina.gob.ar/normativa/nacional/ley-25326-2000-64790/actualizacion); [texto HCDN](https://www2.hcdn.gob.ar/export/hcdn/secparl/dgral_info_parlamentaria/dip/archivos/Ley_25326.pdf)
- Art. 5 inc. 2: excepciones al consentimiento, por ejemplo datos de fuentes de acceso público irrestricto. — [Ley 25.326](https://www2.hcdn.gob.ar/export/hcdn/secparl/dgral_info_parlamentaria/dip/archivos/Ley_25326.pdf)
- Art. 2 define "disociación de datos" como todo tratamiento que impide asociar la información con una persona determinada o determinable. — [Ley 25.326](https://www.argentina.gob.ar/normativa/nacional/ley-25326-2000-64790/actualizacion)
- Decreto 1558/01, art. 5: al pedir el consentimiento hay que dar información acorde al nivel social y cultural de la persona. — [Decreto reglamentario (UNRC)](https://www.unrc.edu.ar/unrc/coedi/docs/meteriales/DECRETO%20REGLAMENTARIO%20DE%20LA%20LEY%2025326,%20SOBRE%20PROTECCION%20DE%20LOS%20DATOS%20PERSONALES.pdf)
- Un editorial de 2009 de FCM-UNC interpreta que, para investigar con datos obtenidos con otro fin, no hace falta consentimiento solo si hay disociación que impida identificar al titular. — [Rev. FCM UNC 2009](https://www.revista2.fcm.unc.edu.ar/Rev.2009.1/Editorial.pdf)
- Varias universidades argentinas incluyen la Ley 25.326 en sus marcos de investigación, por ejemplo como anexo de protección de datos de FHUC-UNL o en el comité de bioética de UNLu. — [FHUC-UNL Anexo 10](https://www.fhuc.unl.edu.ar/investigacion/wp-content/uploads/sites/5/2018/08/ANEXO-10-Protecci%C3%B3n-de-los-datos-Ley_25326.pdf); [CoBioética UNLu](https://www.cobioetica.unlu.edu.ar/sites/www.cobioetica.unlu.edu.ar/files/site/LEY%2025326%20Habeas%20Data_0.pdf)

### Inferences
- Contenido mínimo del consentimiento:
  - qué se captura (rutas de archivo dentro de `DEMO_ROOT`, procesos, apps, conexiones salientes);
  - que el agente **puede ejecutar enforcement** (matar procesos, denegar carpetas). Esto es un riesgo para el voluntario y conviene desactivarlo o dejarlo en modo solo-alerta durante la recolección;
  - dónde se guardan los datos (Redis/Postgres/Supabase, y si están fuera del país);
  - tiempo de retención, derecho de acceso, rectificación y supresión (arts. 14–16), y la posibilidad de retirarse.
- Lo más defendible es seudonimizar el uid y recortar las rutas antes de publicar resultados. Con eso no hay disociación completa, porque las rutas y los destinos re-identifican, así que de todos modos hace falta el consentimiento.
- El perímetro `DEMO_ROOT` del agente ayuda: limita lo capturado y es un argumento de minimización.

### Gaps
- No verifiqué el texto vigente del art. 28 ni si hubo reformas posteriores. Hay que confirmarlo en InfoLEG.
- No busqué si la universidad del autor exige un comité de ética para investigación en informática con seres humanos.
- No revisé si la reforma de la ley de datos personales en discusión cambia algo.

## 4. Datos de una empresa o partner con autorización

### Takeaway
Es la única vía que da positivos reales con autoridad: incidentes confirmados por IR, tickets de helpdesk, "confirm compromised" en un IdP. Exige un convenio, la base legal de la empresa sobre los datos de sus empleados y, casi siempre, que los datos no salgan de la empresa.

### Cited Findings
- El precedente de dataset real con etiquetas de IR es el de Telenor, publicado por Wiefling et al. Los datos originales (más de 3,3 M usuarios de un SSO noruego, feb 2020–feb 2021) **no** se publicaron: se publicó una versión sintetizada. — [arXiv 2206.15139](https://arxiv.org/abs/2206.15139); [rba-dataset](https://www.github.com/das-group/rba-dataset)
- Los IdP empresariales como Entra ID ya generan etiquetas humanas (confirm compromised/safe) que una organización partner podría exportar como ground truth. — [Microsoft Learn](https://learn.microsoft.com/entra/id-protection/howto-identity-protection-risk-feedback)
- Las organizaciones no suelen divulgar brechas por responsabilidad legal y valor de mercado, y eso limita acceder a estos datos. — [Salem & Stolfo CSET'11](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf) (vía snippet)

### Inferences
- Un esquema viable para el PFI: correr el agente en máquinas de la empresa, guardar todo en la infraestructura de la empresa y extraer solo cuentas agregadas (TP/FP/FN/TN e ICs) cruzadas contra sus tickets o incidentes. El dominio de features coincide con el del agente (host Windows), cosa que los datasets de login no ofrecen.
- Aun así, en semanas de captura con decenas de usuarios es probable que haya muy pocos incidentes confirmados. La sección 2 dice que con menos de 10 positivos el IC es muy ancho.

### Gaps
- No encontré modelos de convenio universidad-empresa específicos para telemetría UEBA en Argentina.

## 5. Datasets públicos reales con etiquetas reales (fraude/ATO/login)

### Takeaway
- **ULB Credit Card Fraud** es real (transacciones de Worldline), está anonimizado por PCA y sus etiquetas son de fraude real. Su licencia figura de forma inconsistente entre fuentes (ODC DbCL / ODbL / CC0).
- **IEEE-CIS (Vesta)** es real, pero se rige por las reglas de una competencia de Kaggle: no se puede redistribuir y su uso es no comercial.
- **Wiefling RBA** es **sintetizado** a partir de datos reales con licencia CC BY 4.0. Bajo el criterio del autor no cuenta como dato real, aunque sus etiquetas ATO derivan de un equipo de IR real.
- Los tres son de otro dominio y no validan un modelo de host.

### Cited Findings
- ULB/Worldline: 284.807 transacciones de dos días con 492 fraudes (0,172 %). Las features son el resultado de un PCA, salvo Time y Amount. Surge de una colaboración de investigación de Worldline con el MLG de ULB. — [OpenML 1597](https://api.openml.org/d/1597/json); [Kaggle mlg-ulb (vía baselight)](https://baselight.app/u/kaggle/dataset/mlg_ulb_creditcardfraud)
- La licencia de ULB tiene fuentes en conflicto. Una cita ODC DbCL 1.0 ([opendatacommons DbCL](https://opendatacommons.org/licenses/dbcl/1-0/)), OpenML dice "Database: Open Database, Contents: Database Contents" (ODbL + DbCL) ([OpenML](https://api.openml.org/d/1597/json)), y TU Wien dice CC-0 "per Kaggle terms" ([TU Wien](https://test.researchdata.tuwien.ac.at/records/wkx9c-ngw17)). La página de Kaggle no se pudo leer (WebFetch devolvió solo el título).
- IEEE-CIS Fraud Detection: datos de transacciones reales de Vesta Corporation, liberados en 2019 para la competencia. Para descargarlos hay que aceptar las reglas de la competencia. Fuentes secundarias lo describen como uso no comercial de investigación, sin redistribución de datos crudos. — [amazon-science/fraud-dataset-benchmark](https://www.github.com/amazon-science/fraud-dataset-benchmark); [NVIDIA blog](https://developer.nvidia.com/blog/leveraging-machine-learning-to-detect-fraud-tips-to-developing-a-winning-kaggle-solution/)
- Wiefling RBA: "The data was synthesized from the real-world login behavior of more than 3.3M users" y "The feature values are plausible, but still totally artificial". Las IPs y los user agents se generaron con datos públicos. El RTT se sorteó según la geolocalización. Los tipos de dispositivo son idénticos a los reales. Tiene más de 33 M intentos de login. Licencia CC BY 4.0, con obligación de citar el artículo de ACM TOPS 2022. — [rba-dataset README](https://www.github.com/das-group/rba-dataset); [Zenodo 10.5281/zenodo.6782155](https://zenodo.org/record/6782156)
- El README no aclara si las etiquetas ATO y attack-IP se conservaron de los datos reales o se regeneraron. — [rba-dataset](https://www.github.com/das-group/rba-dataset)
- Los autores validaron el sintético recalculando con él los resultados del paper. — [búsqueda: Zenodo/arXiv 2206.15139](https://arxiv.org/pdf/2206.15139)
- Amazon reúne varios datasets de fraude en el benchmark FDB e indica las condiciones de cada uno, entre ellas IEEE-CIS y ULB. — [fraud-dataset-benchmark](https://www.github.com/amazon-science/fraud-dataset-benchmark)

### Inferences
- Para la regla "solo datos reales" del autor:
  - **ULB** e **IEEE-CIS** califican como reales con etiquetas reales.
  - **Wiefling** no califica, porque es sintetizado.
- Ninguno comparte el feature set del agente: el contrato JSON del evento es invariante y los modelos están entrenados contra él. Lo único que muestran es que el *método* (IsolationForest + calibración) funciona con positivos reales en otro dominio. No sirven como matriz de confusión del sistema UEBA.
- IEEE-CIS no se puede redistribuir, así que en la tesis solo cabe reportar resultados, no versionar los datos.

### Gaps
- No pude confirmar la licencia actual de ULB en la página de Kaggle.
- No vi las reglas oficiales de IEEE-CIS; las cito a través de fuentes secundarias.
- No encontré ningún dataset público de ATO o login con datos *no sintéticos* y etiquetas reales.

## 6. ¿La actividad del autor siguiendo un guion de conducta riesgosa en su propio host es lab/simulación?

### Takeaway
Sí. La literatura la considera simulación. El antecedente más cercano (RUU, Columbia, host Windows) tiene usuarios normales reales y "masqueraders" voluntarios que siguen un escenario, y sus propios autores aclaran que no es ground truth de masquerade sino una simulación de suplantación. Con el criterio del autor, un guion propio cuenta como dato de laboratorio o ejercicio aunque los eventos sean reales a nivel sistema operativo.

### Cited Findings
- RUU ("Are You You?", Ben Salem & Stolfo) es un dataset Windows con datos de usuarios normales reales y sesiones de masquerader simulado; una versión cita 18 usuarios normales y 40 personas como masqueraders. Los autores aclaran que no constituye ground truth de masquerade, sino que simula suplantación. — [core.ac.uk 161439356](https://core.ac.uk/download/161439356.pdf); [sos-vo.org](https://sos-vo.org/system/files/sos_files/Masquerade_Attack_Detection_Using_a_Search-Behavior_Modeling_Approach.pdf)
- Ese diseño se creó porque el dataset Schonlau (UNIX) no tenía datos de atacantes reales: todo eran usuarios comunes. — [core.ac.uk](https://core.ac.uk/download/161439356.pdf)
- LinkedIn (Freeman et al.) también combinó logins reales con *ataques simulados* para evaluar. Es una práctica aceptada, pero se nombra como simulación. — [LinkedIn Engineering](https://engineering.linkedin.com/data/publications/resources/2016/who-are-you--a-statistical-approach-to-reinforcing-authenticatio)

### Inferences
- Una forma honesta de presentarlo: "eventos reales del SO, conducta guionada". Los negativos (uso cotidiano no guionado) sí son reales. Los positivos guionados son simulación de escenario, igual que en RUU.
- Si se usan, conviene separarlos en una tabla aparte rotulada "escenario guionado", fuera de la matriz "solo real".
- Que sea el mismo autor quien conoce el detector y escribe el guion agrega un sesgo de adaptación al detector, que RUU mitiga con terceros voluntarios. Esto es una inferencia mía.
- Para tener positivos reales sin guion, las opciones son:
  - anomalías reales confirmadas por el titular (sección 1), que suelen ser benignas-inusuales, no ataques;
  - incidentes reales de un partner (sección 4).

### Gaps
- No pude leer el PDF de Salem & Stolfo CSET'11 (contenido binario), así que no verifiqué los detalles de IRB, consentimiento ni el conteo exacto de voluntarios en esa versión.
