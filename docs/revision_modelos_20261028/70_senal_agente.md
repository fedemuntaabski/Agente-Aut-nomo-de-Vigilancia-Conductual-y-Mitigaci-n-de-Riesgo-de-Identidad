# Señal del agente (F6 del noveno `/goal`)

Protocolo `11i_`, enmienda 1. P-85. Scripts `g9/extraer_wls_g9.py`, `g9/f6_padre.py`, `g9/f6_costo.py`. Exploratorio. Cifras [V]. Tests: agente 200, API 547.

## Veredicto
**Padre→hijo no pasa: queda informativa.** Los tres `params` están implementados y ninguno cuenta para el nivel ni para el cuantil.

| criterio a α 5 % | resultado | |
|---|---|---|
| FPR sola ≤ 5 % | 3,55 % | pasa |
| semanas dentro de ±50 % de α | 2 de 4: 1,07 %, 5,08 %, 6,02 %, 1,33 % | **no pasa** |

## Medición
LANL 2017 días 1-30, 10.322 usuarios, 28.332 pares distintos, 145.603 usuario-días, sin errores, 30 de 30 días.

| α | pares solos | procesos solos | suma | OR |
|---|---|---|---|---|
| 1 % | 0,57 % | 0,55 % | 0,58 % | 0,66 % |
| 5 % | 3,55 % | 3,48 % | 3,60 % | 3,83 % |
| 7,5 % | 5,26 % | 5,23 % | 5,35 % | 5,64 % |
| 10 % | 6,93 % | 7,00 % | 7,10 % | 7,57 % |

Sumar pares a la novedad de proceso casi no cambia nada: +0,12 puntos a α 5 %. Tampoco dentro de su media hay estabilidad: 0 de 4 semanas. La semana 1 es baja porque la historia recién se forma, lo mismo con la semana 4 en días no hábiles [I]. El criterio no se relaja por eso.

## Implementación
| param | origen | uso en la API |
|---|---|---|
| `carpeta` | `agent/config.etiqueta_carpeta`, relativa a `DEMO_ROOT`, nunca absoluta | explicación y cola |
| `process` en conexiones | `psutil`, tolerante a proceso terminado | explicación: proceso→destino, sin dato real que lo mida |
| `padre` en inicio de proceso | `psutil`, tolerante a `NoSuchProcess`, `AccessDenied`, `OSError` | explicación |

`novedad_service.informativos` guarda en `estado["info"]`, con ventana de 90 días, y no toca `nuevos`. Sin los params el estado no cambia. `EventoIn.params` ya aceptaba claves libres. El dedup incluye `params`: dos eventos que solo difieren en un param opcional no se colapsan, y un evento reenviado es idéntico. ISO, features y tipos de evento sin cambios: el contrato crece solo en `params` opcionales (P-85). Modelos no reentrenados.

## Costo
Micro en esta PC, 189 procesos: `padre` 10 ms por proceso nuevo, nombre 1,2 ms por conexión nueva. 174 de 189 resolvieron padre. Solo corre para procesos nuevos: el peor caso teórico, todos nuevos en un ciclo, es 985 ms. **RNF-02 no se midió con el agente corriendo:** el bench necesita 30 min de agente real, y esto no reemplaza esa medición.
