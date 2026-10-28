# Otro dataset real, liviano y con licencia apta (2026-10-28)

Pedido del autor: un dataset **real (no sintético)**, sin problemas de licencia para un trabajo académico, más liviano que OpTC y útil para este caso. Verificado en las fuentes el 28/10; lo no verificado está marcado.

## Recomendación

### 1. LANL "Comprehensive, Multi-Source Cyber-Security Events" (2015). Recomendado.
- **Qué es:** 58 días consecutivos de la red corporativa real de Los Alamos National Laboratory. 1.648 millones de eventos, 12.425 usuarios, 17.684 computadoras [V, página oficial].
- **Etiquetas reales:** `redteam.txt.gz` (4,8 KB) marca los eventos de autenticación de compromisos **reales** de un red team dentro de esos datos [V]. Ataques ejecutados por personas, sin inyección.
- **Licencia: CC0 1.0** (LANL renunció a los derechos de autor) [V]. Uso académico sin restricciones; citar igual es buena práctica: Kent, A. D. (2015), *Comprehensive, Multi-Source Cyber-Security Events*, Los Alamos National Laboratory, doi:10.17021/1179829.
- **Peso:** para este caso alcanza con `auth.txt.gz` (7,2 GB comprimido) y `redteam.txt.gz`. Es mucho menos que OpTC (cientos de GB). Opcional: `proc.txt.gz` (2,2 GB, inicio/fin de procesos). No hace falta `flows` (1,1 GB) ni `dns` (177 MB).
- **Descarga:** https://csr.lanl.gov/data/cyber1/ . Pide un formulario corto (email y uso previsto); después se baja cada archivo por separado [V].
- **Encaje con el PFI:**
  - Cada evento de `auth` es `tiempo, usuario origen, usuario destino, PC origen, PC destino, tipo de autenticación, tipo de logon, orientación, éxito/falla`. Mapea a `login_successful`/`login_failed` del vocabulario del agente. Con `proc` se suman `app_enabled`/`app_disabled`.
  - Permite **ROC-AUC y recall reales por usuario-día**: positivos = usuario-días con eventos del red team; negativos = el resto.
  - Sirve para Markov (secuencias de PC destino y tipo de logon por usuario, que es justo el movimiento lateral) y para un ISO de dominio "autenticación".
- **Limitaciones:** solo autenticación (y procesos): no hay eventos de archivo, así que no mide exfiltración. Identificadores anonimizados (`U123`, `C456`), el motivo por el que se lo había descartado antes ("anonimización excesiva"); para perfiles por usuario no importa, porque se compara a cada uno consigo mismo. El ataque es un compromiso de credenciales, no un insider.
- **Cómo trabajarlo en 16 GB:** leer `auth.txt.gz` en streaming (como `extraer_ecar_detalle.py`) y quedarse solo con los usuarios del red team más una muestra de negativos, o agregar directo a usuario-día y usuario-hora.

### 2. Schonlau et al. "Masquerading user data" (SEA, 2001). Complementario, muy liviano.
- **Qué es:** comandos UNIX **reales** de 50 usuarios, 15.000 comandos cada uno. Los primeros 5.000 son limpios; en los 10.000 restantes se insertaron bloques de **comandos reales de otros usuarios** como masquerade [V, descripción en la literatura]. Es el mismo método que S1 de CLUE (intercambio de historiales reales), que el autor acepta como real.
- **Peso:** unos pocos MB.
- **Licencia: no verificada.** Se distribuye desde la página del autor (schonlau.net) y se usa en decenas de papers académicos desde 2001, pero no encontré un texto de licencia. Antes de publicar resultados, confirmar en la página o escribirle al autor [I].
- **Para qué sirve:** validar **el Markov por usuario contra un benchmark público clásico**, con resultados publicados contra los cuales comparar (Bayes uno contra muchos, Markov, compresión; ver Schonlau et al., *Statistical Science* 16(1), 2001). No tiene timestamps ni tipos de evento del agente, así que no sirve para ISO ni para la escala del dominio.

## Descartados en esta búsqueda

| dataset | motivo |
|---|---|
| CERT r4.2-r6.2 | sintético |
| TRACE-IT (IEEE DataPort, 2025-26) | mezcla CERT (sintético) con 10 usuarios cuyas etiquetas salen de reglas predefinidas, no de incidentes; requiere suscripción; sin licencia publicada [V] |
| RUU, WUIL | masquerade simulado con scripts (según `Datasets reales complementarios a CLUE-LDS.md` y la revisión de Homoliak et al.) |
| TWOS | real, pero la disponibilidad sigue sin verificar |
| LANL 2017 Unified Host and Network | real y Windows, pero sin etiquetas de ataque |

## Fuentes
- LANL cyber1: https://csr.lanl.gov/data/cyber1/ y https://www.osti.gov/biblio/1179829
- TRACE-IT: https://ieee-dataport.org/documents/trace-it-real-world-cert-insider-threat-data
- Schonlau et al. 2001: https://www.projecteuclid.org/euclid.ss/998929476 ; limitaciones de SEA en Ben Salem y Stolfo, CSET 2011: https://static.usenix.org/events/cset11/tech/final_files/Salem.pdf
- Revisión de datasets de insider threat: https://arxiv.org/pdf/1805.01612
