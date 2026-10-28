# Investigación de datasets reales con licencia permisiva (2026-10-28)

Pedido del autor: datasets **reales** (ni sintéticos ni armados en laboratorio), **sin restricciones de licencia o con licencias poco restrictivas**, priorizando los que mejoren los modelos actuales. Fuentes consultadas el 28/10; lo no verificado en la fuente primaria queda marcado [I].

## Criterios

1. **Real:** actividad de personas u organizaciones reales en su trabajo normal. Las etiquetas de ataque, si existen, vienen de ataques ejecutados por personas (red team, incidentes), no de inyecciones ni guiones del investigador.
2. **Licencia:** dominio público, CC0, CC BY o equivalente. Se excluye lo que exige un acuerdo firmado, un permiso escrito o una suscripción paga.
3. **Utilidad para este sistema:** ¿sirve para entrenar o calibrar ISO, el Markov o la rareza? ¿Da FPR real? ¿Da detección con etiquetas reales? ¿Se parece al dominio del agente (host Windows)?

## Recomendados

| dataset | real | licencia | etiquetas | qué aporta | prioridad |
|---|---|---|---|---|---|
| **LANL 2017 "Unified Host and Network Data Set"** | sí: 90 días de logs Windows de la red corporativa de LANL (autenticación y **procesos**) más netflow | **renuncia total de derechos** (estilo CC0) [V, csr.lanl.gov/data/2017] | no | El más cercano al dominio del agente: eventos de host Windows reales (logon 4624/4625, inicio de proceso 4688) para entrenar un **ISO de dominio host** con variables por tasa, **calibrar el umbral móvil** y medir **FPR real** en hosts Windows. Cita: Turcotte, Kent y Hash (2018), *Data Science for Cyber-Security*, World Scientific | **1** |
| **LANL 2015 `proc.txt.gz`** (ya descargado) | sí: inicio y fin de procesos por usuario y equipo, mismos 58 días que `auth` | CC0 [V] | red team (solo autenticación) | Probar la **rareza de proceso** (análoga a la de destino) en los usuario-días atacados: en el agente, "proceso nunca visto por este usuario" es la señal directa. Costo cero de descarga | **1** |
| **LANL 2015 `auth`** (ya usado) | sí | CC0 [V] | red team real | Ya medido (`18b_`). Queda para medir el detector de novedad dentro del OR y el reparto de presupuesto por dominio | hecho |
| **DARPA OpTC** (parcialmente descargado) | telemetría real de ~500 hosts Windows; ataques de un red team humano. **Matiz:** es un ejercicio sobre una red instrumentada para el programa, y el origen de la actividad benigna de fondo no está documentado (puede incluir emulación) [I, `00_supuestos_y_dudas.md`] | DARPA declara "public domain" para los datos del programa Transparent Computing en IEEE DataPort [I: la página no nombra OpTC] | red team real (PDF de ground truth) | La única fuente con ataques humanos sobre telemetría de host Windows parecida al agente. Bajo el criterio estricto "nada de laboratorio" queda **condicional**: usarlo rotulado como "ejercicio de red team", nunca como tráfico de producción | **2** (condicional) |
| **CLUE-LDS** (vigente) | sí | CC BY 4.0 [V] | no | Base actual; S1 (intercambio de historiales reales) como métrica de identidad | vigente |

## Condicionales (útiles, pero con una salvedad que hay que resolver antes)

| dataset | real | licencia | salvedad | uso posible |
|---|---|---|---|---|
| **GH Archive** (eventos públicos de GitHub, 2011-hoy) | sí: actividad real de millones de usuarios con tipos de evento (push, issues, PR, fork…) | el código y la web son MIT / CC BY 4.0; el **archivo de eventos no declara licencia** y advierte derechos de terceros [V, repo de gharchive.org]. Hay un espejo en Hugging Face bajo ODC-By [V] | sin etiquetas de compromiso; dominio de colaboración en la nube (más cerca de CLUE que del agente) | Población enorme para validar el **perfil Markov de identidad a escala** con intercambio de historiales reales (método S1) y para FPR proxy con usuarios que CLUE no tiene. Confirmar licencia antes de publicar |
| **Corpus de sockpuppets de Wikipedia** (Solorio, Hasan y Mizan, LREC 2014) | sí: casos reales confirmados por investigaciones de la comunidad | Creative Commons, variante no verificada [I] | dominio de texto (estilo de escritura), lejos del agente | Solo como ejemplo de etiqueta real de "misma persona, varias cuentas"; prioridad baja |

## Descartados

| dataset | motivo |
|---|---|
| SEA (Schonlau) | etiquetas construidas por inserción; sin licencia publicada (`18c_sea.md`) |
| Greenberg (168 usuarios UNIX, 1988) | real, pero exige permiso escrito del autor y prohíbe redistribuir [V] |
| Balabit Mouse Dynamics | licencia no encontrada; otra modalidad (mouse) [V] |
| TWOS (SUTD) | competencia gamificada (comportamiento escenificado); disponibilidad actual no verificada [V] |
| RUU, WUIL | masquerade simulado con scripts; RUU además exige acuerdo |
| CERT r4.2-r6.2, Splunk BOTS, OTRF/Mordor, CIC-IDS, UNSW-NB15 | sintéticos o de laboratorio |
| flaws.cloud (CloudTrail) | entorno de desafío (CTF); licencia del dataset no verificada [V] |
| LANL 2015 `flows`, `dns` | sin relación con el agente (red), sin etiquetas propias |

## Recomendación

1. **Bajar LANL 2017** (host Windows real, CC0) y usar `proc.txt` de LANL 2015, que ya está en disco. Son los únicos datos **reales, de producción y sin restricciones** del dominio del agente (procesos y logons de Windows). Permiten:
   - un modelo de dominio host (ISO por tasa + novedad de proceso/destino) entrenado con datos reales;
   - FPR real y calibración del umbral móvil en hosts Windows;
   - medir con el red team de LANL 2015 si la novedad de proceso suma a la de destino.
2. **OpTC** sigue siendo la única fuente con ataques humanos en hosts Windows; terminar la descarga (`21_`), rotulado como ejercicio.
3. **GH Archive**, solo si se confirma la licencia, para probar el perfil de identidad a escala.

Fuentes: [LANL 2017](https://csr.lanl.gov/data/2017/), [arXiv 1708.07518](https://arxiv.org/pdf/1708.07518), [LANL 2015](https://csr.lanl.gov/data/cyber1/), [IEEE DataPort, DARPA TC](https://ieee-dataport.org/keywords/tc), [OpTC README](https://github.com/FiveDirections/OpTC-data), [GH Archive](https://gharchive.org/), [repo de GH Archive](https://github.com/stjordanis/gharchive.org), [Greenberg](https://saul.cpsc.ucalgary.ca/pmwiki.php/HCIResources/UnixDataReadme), [Balabit](https://arxiv.org/pdf/1810.04668), [TWOS](https://repository.urosario.edu.co/handle/10336/22495), [sockpuppets Wikipedia](https://arxiv.org/abs/1310.6772), [flaws.cloud](https://itnext.io/cloud-detection-at-scale-on-a-laptop-e46540322856), [SEA](https://www.schonlau.net/intrusion.html).
