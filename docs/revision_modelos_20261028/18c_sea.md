# F4c: SEA de Schonlau — salteada (2026-10-28)

**Decisión:** no se descarga ni se mide. El autor pidió usarlo solo si es "100 % real, no sintético ni de laboratorio".

| aspecto | SEA | fuente |
|---|---|---|
| actividad | comandos UNIX reales registrados con `acct` (un comando por línea, sin argumentos), 50 usuarios × 15.000 comandos | https://www.schonlau.net/intrusion.html [V] |
| "ataques" | **construidos**: bloques de 100 comandos de otros usuarios (que no están entre los 50) insertados en los 10.000 comandos de prueba; un bloque arranca masquerade con 1 % de probabilidad y sigue con 80 %; ~5 % de los datos de prueba | ídem [V] |
| licencia | no publicada (la página solo dice "contact me") | ídem [V] |
| dominio | consola UNIX; sin horario ni tipos de evento del agente; no sirve para ISO | `20_datasets_alternativos_livianos.md` |

Es el mismo método que S1 de CLUE (intercambio de historiales reales): la etiqueta de ataque la fabrica el investigador. No agrega una clase de evidencia que el proyecto no tenga ya, y la licencia queda sin resolver. Las métricas con ataques ejecutados por personas salen de LANL 2015 (`18b_lanl.md`) y OpTC (`18_optc_ampliado.md`).

Si el autor cambia de criterio: bajar `masquerade-data.zip` y `masquerade_summary.txt` de esa página a `data/Dataset/sea/`, y el protocolo estándar es 5.000 comandos de entrenamiento, bloques de 100, etiquetas de `masquerade_summary.txt`, comparando con Schonlau et al., *Statistical Science* 16(1), 2001.
