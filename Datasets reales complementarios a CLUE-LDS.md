# Datasets reales complementarios a CLUE-LDS

Oct 23, 2026 · @Santi-Fede

## Recomendación

Si hay que usar uno solo junto con CLUE-LDS, que sea **DARPA OpTC**: es el único que hoy se descarga sin trámite, es de dominio público, trae ground truth de un red team humano y sus eventos (archivo, proceso, red, login) caen directo en los 9 tipos que ya traduce el agente. **RUU** es el que mejor representa el problema (sustitución de identidad en un host Windows), pero requiere firmar un acuerdo y su sitio no respondió. Dejalo como trabajo futuro, igual que **TWOS**, cuya disponibilidad no pude confirmar. **TC E3/E5** no conviene: son grafos de procedencia sin usuario humano.

| Prioridad | Dataset | Para qué | Esfuerzo estimado | Riesgo principal |
| --- | --- | --- | --- | --- |
| 1 | OpTC (subconjunto) | Prueba de transferencia sobre telemetría Windows real con ataque humano etiquetado | 1 a 2 días: bajar pocos hosts de un día, adapter eCAR → `EventoIn`, puntuar | Ataque externo (APT), no insider; bajo recall esperable |
| 2 | RUU | Masquerade humano en Windows, la amenaza que el PFI dice atacar | Semanas: firmar, esperar acceso, 10 GB, adapter | Acceso incierto; ataque en otro equipo |
| 3 | TWOS | Insiders y masqueraders humanos con logon y HTTP | Desconocido hasta conseguir los datos | Sitio sin verificar |
| — | TC E3/E5 | No recomendado | Alto | Otro dominio y otro formato |

Dos advertencias antes de decidir:

- **Lo que mide OpTC**: con el modelo entrenado en CLUE-LDS, OpTC mide si el modelo *transfiere* a un host Windows, no si detecta insiders. Es defendible como "prueba de brecha de dominio", no como validación de eficacia. Las cifras no se mezclan con las de CLUE-LDS.
- **Tiempo**: la entrega del 20/10 ya pasó y en el repo hay una rama `estudio/defensa-27-10`. Si la defensa es el 27/10, mi recomendación es no agregar un experimento nuevo al documento. Mencioná OpTC y RUU como validación externa planificada, con esta justificación, y hacé el piloto sólo si queda listo antes del 25/10.

## Punto de partida

El modelo no consume telemetría de host nativa: consume eventos con el vocabulario de CLUE-LDS (44 tipos de colaboración de archivos), y el agente traduce sus señales a ese vocabulario. Cualquier dataset nuevo tiene que pasar por la misma traducción para poder puntuarse sin reentrenar.

Lo que verifiqué en el repo de código (rama más reciente, `estudio/defensa-27-10`, commit `6e1d452` del 21/10):

- **Campos que lee el motor** (`agent/collectors.py`, `EventFactory.build`): `uid`, `uidType`, `time`, `type` y `location.countryCode`. Nada más.
- **Señales del agente → tipo CLUE**: archivo creado/modificado/renombrado/borrado → `file_created`/`file_written`/`file_renamed`/`file_deleted`; proceso iniciado/terminado → `app_enabled`/`app_disabled`; conexión saliente → `public_share_accessed`; arranque/parada del agente → `login_successful`/`logout_occured`. Las lecturas de archivo no generan señal.
- **Isolation Forest** (unidad usuario-día, 8 variables): `n_events`, `n_distinct_types`, `n_distinct_countries`, `n_file_events`, `n_login_events`, `avg_hour`, `off_hours_ratio`, `type_entropy` (`dataset_metricas_pfi75.md`).
- **LSTM Autoencoder** (ventanas de 50 eventos, 8 variables): tipo codificado, hora y día de semana en seno/coseno, segundos desde el evento previo, cambio de país y cambio de tipo.
- **CLUE-LDS**: el repo ya registra la cita (Landauer, Skopik, Höld y Wurzenberger, 2022, Zenodo, DOI 10.5281/zenodo.7119953) y la licencia CC BY 4.0 (`CLAUDE.md:174`), y el LaTeX la cita en `chapters/datos.tex`. Ojo: `docs/data/arquitectura_data.md:64` todavía describe `clue.json` como sintético, lo que contradice al resto del repo y al documento. Conviene corregirlo antes de la defensa.

Consecuencia práctica: de cada dataset alternativo sólo sirven los eventos que se puedan mapear a archivo, proceso, red y login, con usuario, hora y (si existe) país. Teclado, mouse, registro, DNS o grafos de procedencia completos no entran en el modelo tal como está.

**Fecha**: la memoria del proyecto dice entrega el 20/10/2026, ya vencida. En el repo hay una rama `estudio/defensa-27-10` y un índice titulado "defensa 27/10", lo que sugiere una defensa el 27/10/2026. Es una inferencia por el nombre de la rama, no una fecha confirmada: confirmala vos.

## Ficha de los cuatro candidatos

De los cuatro, sólo OpTC y TC E3/E5 tienen hoy un link de descarga público que pude abrir; RUU y TWOS dependen de sitios que no respondían y de condiciones que no pude leer.

| Dataset | Qué contiene (verificado) | Cómo se generó lo malicioso | Encaje con los 9 tipos del agente | Acceso hoy |
| --- | --- | --- | --- | --- |
| [DARPA OpTC](https://github.com/FiveDirections/OpTC-data) | 500 hosts Windows 10, otoño 2019, \~1 TB comprimido (Drive) o 287,6 GB (`OpTC.tar.gz` en DataPort). Objetos eCAR: FLOW, FILE, PROCESS, REGISTRY, USER\_SESSION y otros; FLOW+FILE+PROCESS son más del 90 % ([Anjum et al., SACMAT 2021](https://ar5iv.labs.arxiv.org/html/2103.03080)). Campos `hostname`, `principal`, `timestamp` | Red team humano (APT, ataque externo); ground truth en `OpTCRedTeamGroundTruth.pdf`. Malicioso ≈ 0,0016 % de los eventos | **Alto**: archivo, proceso, flujo de red y login/logout mapean directo a los 9 tipos | [Google Drive de Five Directions](https://drive.google.com/drive/u/0/folders/1n3kkS3KR31KUegn42yk3-e6JkZvf0Caa) o [IEEE DataPort](https://ieee-dataport.org/open-access/operationally-transparent-cyber-optc) (pide cuenta IEEE gratuita) |
| RUU "Are You You?" (Columbia) | Sensor de host Windows (XP, luego 7): procesos, registro, archivos, ventanas, DLL. 18 usuarios normales, \~4 días y >500.000 registros por usuario, >10 GB ([Ben Salem y Stolfo, CSET](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf)) | Estudiantes voluntarios con un guion (malicioso/benigno/neutro) usando 15 min un equipo preparado en laboratorio. Las cifras difieren entre papers: 14, 40 o 60 masqueraders; 18 o 34 usuarios normales | **Medio**: proceso y archivo sí; no hay red ni login. Las sesiones masquerader son de otro equipo, no del equipo de la víctima | Link del paper: `www1.cs.columbia.edu/ids/RUU/data/`. No respondió desde acá. Requiere firmar un acuerdo de uso |
| TWOS (SUTD) | 24 estudiantes en 6 equipos, 5 días, 320 h. Teclado, mouse, monitor de host (procesos y archivos), HTTP vía proxy, SMTP, logon/logoff de Windows ([paper JoWUA 2018](https://isyou.info/jowua/papers/jowua-v9n1-3.pdf)) | Humanos reales en un juego: 18 h de masquerader (credenciales de otro equipo, 90 min) y al menos 2 traidores | **Alto en teoría**: procesos, archivos, logon y HTTP | El paper remite a `cyberlab.sutd.edu.sg/twos-dataset`. No pude abrirlo (bloqueo de robots) ni encontré un espejo. **Disponibilidad sin verificar** |
| DARPA TC E3 y E5 | Trazas de procedencia en formato CDM (Avro, convertible a JSON) de 5 equipos TA1 (CADETS, ClearScope, FiveDirections, THEIA, TRACE) ([README E3](https://github.com/darpa-i2o/Transparent-Computing/blob/master/README-E3.md)) | Red team (TA5.1) con reporte de ground truth. En E3 hubo un período benigno guionado al inicio y tráfico benigno de fondo | **Bajo**: grafos de procedencia por sistema, sin noción de usuario humano. Sólo FiveDirections apuntaba a Windows (dato de la literatura, no del README) | [Drive E3](https://drive.google.com/open?id=1QlbUFWAGq3Hpl8wVdzOdIoZLFxkII4EK) y [Drive E5](https://drive.google.com/drive/folders/1okt4AYElyBohW4XiOBqmsvjwXsnUjLVf), según el [repo darpa-i2o](https://github.com/darpa-i2o/Transparent-Computing) |

Correcciones a la tabla que te pasó VS Code:

- **IEEE DataPort TC**: no encontré una ficha de TC E3/E5 en DataPort. La única bajo "transparent computing" es OpTC. TC se baja del Drive que enlaza el repo de DARPA.
- **OpTC "benigno guionado"**: el README de OpTC sólo dice que el tráfico benigno corrió en paralelo al red team. No encontré una fuente primaria que diga cómo se generó. El guion benigno sí está documentado para TC E3. Tratalo como no verificado para OpTC.
- **RUU "benigno en sus propias PCs"**: es correcto para los usuarios normales. Pero los masqueraders trabajaron en un equipo de laboratorio, así que no hay datos del ataque en la máquina de la víctima.
- **TWOS**: el DOI 10.22667/JOWUA.2018.03.31.054 es el del paper, no el del dataset. El dataset no tiene DOI propio que yo haya encontrado.

## Descartados

Los tres descartes se sostienen, aunque uno por un motivo distinto al que dio VS Code.

| Dataset | Motivo verificado | Licencia o acceso |
| --- | --- | --- |
| WUIL ([Camiña et al., Expert Systems with Applications 41(3), DOI 10.1016/j.eswa.2013.08.022](https://www.researchgate.net/publication/256096283_The_Windows-Users_and_-Intruder_simulations_Logs_Dataset_WUIL_An_Experimental_Framework_for_Masquerade_Detection_Mechanisms)) | Usuarios legítimos reales, pero "masquerade sessions were simulated using batch scripts" ([Homoliak et al., ACM CSUR, arXiv 1805.01612](https://arxiv.org/pdf/1805.01612)). Incumple el criterio de cero sintéticos en etiquetas | A pedido de los autores. Condiciones no verificadas |
| OTRF Security Datasets (ex Mordor) | Ataques reproducidos en laboratorio con herramientas ofensivas (Empire, Covenant, Mimikatz, etc.). Cada captura es corta y no hay línea base de un usuario. No sirve para perfilar comportamiento | MIT, verificado en el [archivo LICENSE](https://raw.githubusercontent.com/OTRF/Security-Datasets/master/LICENSE) (© 2021 Open Threat Research Forge). El README dice GPL-3.0 en otra sección: contradicción del propio repo |
| IBM Cloud Console ([Zenodo 14062900](https://zenodo.org/records/14062900)) | Telemetría de servicio (conteos de requests, códigos HTTP, tiempos de respuesta) de 4,5 meses. No tiene usuarios. **Corrección**: la ficha de Zenodo lo describe como datos operativos reales con anomalías etiquetadas por herramientas internas de IBM. No encontré la mezcla de trazas sintéticas que mencionó VS Code | CC BY 4.0 |

## Licencias: qué te restringe cada una

OpTC y TC son de dominio público y casi no restringen nada; CLUE-LDS exige atribución; RUU y TWOS tienen condiciones que no pude leer y por eso son el riesgo legal real.

| Dataset | Licencia | Uso académico | Redistribuir los datos | Publicar resultados | Atribución | Fuente |
| --- | --- | --- | --- | --- | --- | --- |
| CLUE-LDS | CC BY 4.0 | Sí | Sí, con atribución, link a la licencia y aviso de cambios | Sí | Obligatoria | [Zenodo 7119953](https://zenodo.org/records/7119953) |
| DARPA OpTC | Dominio público ("Distribution A: Approved for public release: distribution unlimited"), datos "as-is" sin garantía | Sí | Sí | Sí | No obligatoria; citar es buena práctica | [README OpTC](https://github.com/FiveDirections/OpTC-data), [DataPort](https://ieee-dataport.org/open-access/operationally-transparent-cyber-optc) |
| DARPA TC E3/E5 | Dominio público, "as-is" | Sí | Sí | Sí | No obligatoria; citar es buena práctica | [README darpa-i2o](https://github.com/darpa-i2o/Transparent-Computing) |
| RUU | "Usage license agreement" que hay que firmar. Texto no verificado | Según el acuerdo | Asumir que **no** hasta leerlo | Asumir que sí con cita (los propios autores lo usan en papers), pero confirmarlo en el acuerdo | Asumir obligatoria | [Ben Salem y Stolfo](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf) |
| TWOS | Sin licencia publicada que yo haya podido ver. El paper dice "publicly accessible for further research purposes" | Aparentemente sí | Asumir que no | Con cita | Asumir obligatoria | [paper JoWUA](https://isyou.info/jowua/papers/jowua-v9n1-3.pdf) |
| OTRF Security Datasets | MIT | Sí | Sí, conservando el aviso de copyright y la licencia | Sí | Aviso de copyright si redistribuís | [LICENSE](https://raw.githubusercontent.com/OTRF/Security-Datasets/master/LICENSE) |
| IBM Cloud Console | CC BY 4.0 | Sí | Sí, con atribución | Sí | Obligatoria | [Zenodo 14062900](https://zenodo.org/records/14062900) |

Tres aclaraciones que un tutor puede preguntar:

- **CC BY 4.0 y los modelos**: los artefactos entrenados con CLUE-LDS (Isolation Forest, LSTM, scalers) son material derivado. Podés publicarlos y usarlos, siempre que la atribución y el aviso de cambios acompañen.
- **IEEE DataPort**: la ficha de OpTC dice "Open Access" y a la vez pide iniciar sesión (alcanza una cuenta IEEE gratuita). Bajarlo de ahí puede sumar los términos de uso de DataPort, que no revisé. El Drive de Five Directions evita esa duda.
- **CC BY-NC del paper TWOS**: la página de JoWUA muestra un ícono CC BY-NC. Eso es inferencia por el nombre de la imagen, y aplica al artículo, no al dataset.

## Cómo integrar el cumplimiento en el PFI

Alcanza con tres piezas: la cita en el LaTeX, un archivo de avisos de datos en el repo de código y la regla de no subir datos, que el `.gitignore` ya aplica (`/data/`, `data/raw/*`, `data/**/*.json`).

**1. Documento LaTeX** (`biblio.bib` usa biblatex con biber, estilo iso-authoryear). CLUE-LDS ya está bien citado como `Landauer2022Dataset`, con DOI y nota de licencia. Para OpTC, si lo usás, una entrada con los datos verificados de DataPort:

```latex
@online{Arantes2021OpTC,
  author    = {Arantes, Rody and Weir, Carl and Hannon, Henry and Kulseng, Marisha},
  title     = {Operationally Transparent Cyber ({OpTC})},
  year      = {2021},
  publisher = {IEEE Dataport},
  doi       = {10.21227/edq8-nk52},
  note      = {Publicado por DARPA en dominio público (Distribution A)},
}
```

En `chapters/datos.tex`, una frase por dataset con fuente, licencia y uso: "Para la evaluación complementaria se utiliza OpTC \\parencite{Arantes2021OpTC}, publicado por DARPA en dominio público. Se usa sólo para evaluación y no se redistribuye." Para RUU o TWOS, la cita del paper que pidan los autores en el acuerdo, más una frase que diga que se usaron bajo ese acuerdo.

**2. Repo de código**: hoy no hay `LICENSE` ni `NOTICE` en la raíz (verificado). Un `DATASETS.md` (o `NOTICE`) en la raíz con, por dataset: nombre, autores, DOI o URL, licencia, dónde se descarga, qué se usó y si se modificó. Para CLUE-LDS:

```markdown
## CLUE-LDS
Landauer, M.; Skopik, F.; Höld, G.; Wurzenberger, M. (2022).
Cloud-based User Entity Behavior Analytics Log Data Set. Zenodo.
https://doi.org/10.5281/zenodo.7119953
Licencia: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
Cambios: limpieza y clasificación por uid, agregación usuario-día y
secuencias de 50 eventos. Los modelos en models/ derivan de estos datos.
Los datos no se incluyen en este repositorio.
```

**3. No redistribuir**: un script o `data/README` con el link oficial y el checksum esperado reemplaza a subir datos. Para RUU guardá el acuerdo firmado fuera del repo público. Si el acuerdo lo exige, tampoco publiques muestras ni eventos crudos en el informe o el dashboard: sólo métricas agregadas.

Aparte, y fuera del alcance de datasets: el repo de código no tiene licencia propia, así que técnicamente nadie puede reutilizarlo. Es una decisión de ustedes, no un incumplimiento.

## Sin verificar y próximos pasos

No pude verificar:

- Que el sitio de TWOS siga vivo y bajo qué condiciones entrega los datos.
- Que el sitio de RUU siga vivo y el texto del acuerdo de uso.
- Cómo se generó el tráfico benigno de OpTC.
- El sistema operativo de cada equipo TA1 en TC E3/E5 (el README no lo dice).
- Los términos de uso propios de IEEE DataPort.
- La fecha de defensa (el 27/10 es inferencia por el nombre de una rama).

Próximos pasos, en orden:

1. Confirmar la fecha de defensa y decidir si entra el piloto con OpTC.
2. Agregar `DATASETS.md` al repo de código y corregir `docs/data/arquitectura_data.md:64`, que todavía llama sintético a CLUE-LDS. Son 20 minutos y cierran una pregunta fácil del tribunal.
3. Si hay piloto: bajar sólo `ecar` de un día de ataque (por ejemplo 23Sep19) para pocos hosts que figuren en `OpTCRedTeamGroundTruth.pdf`, más la noche benigna 23Sep19-night, y escribir un adapter eCAR → `EventoIn` con la misma tabla de `agent/collectors.py`.
4. Para después de la defensa: pedir RUU firmando el acuerdo y escribir a los autores de TWOS.

## Fuentes

- [CLUE-LDS en Zenodo](https://zenodo.org/records/7119953)
- [OpTC en IEEE DataPort](https://ieee-dataport.org/open-access/operationally-transparent-cyber-optc) y [repo FiveDirections/OpTC-data](https://github.com/FiveDirections/OpTC-data)
- [Anjum, Iqbal y Hamelin, SACMAT 2021 (arXiv 2103.03080)](https://ar5iv.labs.arxiv.org/html/2103.03080)
- [Repo darpa-i2o/Transparent-Computing](https://github.com/darpa-i2o/Transparent-Computing) y [README E3](https://github.com/darpa-i2o/Transparent-Computing/blob/master/README-E3.md)
- [Guerra et al., arXiv 2608.01454](https://arxiv.org/pdf/2608.01454) (sobre benchmarks de procedencia)
- [Harilal et al., TWOS, JoWUA 9(1) 2018](https://isyou.info/jowua/papers/jowua-v9n1-3.pdf) y [ficha del artículo](https://jowua.com/article/jowua-v9n1-3/70344/)
- [Ben Salem y Stolfo, RAID 2011](https://ids.cs.columbia.edu/sites/default/files/RAID_2011_0.pdf) y [CSET](https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf)
- [Homoliak et al., ACM CSUR (arXiv 1805.01612)](https://arxiv.org/pdf/1805.01612)
- [WUIL en ResearchGate](https://www.researchgate.net/publication/256096283_The_Windows-Users_and_-Intruder_simulations_Logs_Dataset_WUIL_An_Experimental_Framework_for_Masquerade_Detection_Mechanisms)
- [OTRF Security Datasets, LICENSE](https://raw.githubusercontent.com/OTRF/Security-Datasets/master/LICENSE)
- [IBM Cloud Console en Zenodo](https://zenodo.org/records/14062900)
