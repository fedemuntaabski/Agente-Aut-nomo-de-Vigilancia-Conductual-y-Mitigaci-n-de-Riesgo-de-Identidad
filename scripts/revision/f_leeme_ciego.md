# Etiquetado de casos de comportamiento · ronda __RONDA__ · entrega __ENTREGA__

Gracias de nuevo. Son **__N__ usuario-día** reales de la misma nube de archivos de la vez anterior (logs seudonimizados).
**Esta vez no hay etiqueta propuesta**: decidís vos, desde cero, con la ficha.

## La pregunta (la misma)
> Con esta ficha delante, ¿un analista SOC razonable abriría el caso para mirarlo?

No es si hubo un ataque. Es juicio de triage.

| respuesta | cuándo | ejemplo |
|---|---|---|
| `merece_revision` | Hay una señal concreta que se aparta de lo habitual de **ese** usuario, o es riesgosa por sí misma, **y** la ficha no trae una explicación benigna evidente. | Link público sobre una carpeta con cientos o miles de rutas previas, en alguien que casi no comparte. Cientos de borrados y después vaciado de la papelera. |
| `no_merece` | Rutina, o un desvío que se explica solo. Si lo descartás como rutina en medio minuto, es esto. | Solo logins (2 a 6 eventos). El `admin_settings_changed` de `ldap` de siempre, cada 5 minutos. Miles de lecturas a ritmo de sincronización sobre carpetas que ya usaba. |
| `no_se_puede_saber` | Menos de 5 días de historia **y** algo que solo se juzga contra la historia; o la decisión depende de un dato que la ficha no puede traer. No es salida de emergencia. | Primera semana de una cuenta, con una barrida grande sobre carpetas nuevas. |

"Raro" no alcanza: más eventos que nunca, pero de los mismos tipos, en las mismas carpetas y al mismo ritmo, es `no_merece`.

## Cómo hacerlo
1. Abrí `revision.html` con doble clic (no necesita internet ni instalar nada). Escribí tu nombre arriba.
2. Para cada caso, leé la ficha y marcá:
   - el **veredicto** (teclas 1, 2, 3);
   - la **categoría** principal;
   - la **confianza** (1 a 3);
   - la **severidad**, solo si es `merece_revision`.

   El comentario es opcional, pero vale mucho en `merece_revision` y en confianza 1. `j` y `k` pasan de caso; `?` abre los criterios.
3. Todo se guarda solo en ese navegador. **Exportá el CSV cada tanto** (botón de arriba) y al terminar devolvé `planilla_ronda__RONDA___entrega___ENTREGA__.csv`. Si cambiás de navegador o de PC, **Importar CSV** recupera lo que ya hiciste.

Si preferís trabajar en una planilla: `planilla_ronda__RONDA__.csv` tiene las mismas columnas (`veredicto`, `categoria`, `categoria_2`, `severidad`, `confianza`, `comentario`). Las fichas están en `fichas/`.

## Criterios
El botón **Criterios (?)** del HTML y el archivo `criterios.md` tienen la tabla de señales por categoría y los casos ancla. Son los mismos de la primera vez.

## Cómo leer una ficha
Las horas están en hora de Viena. `*` = carpeta que ese usuario nunca había tocado; "antes N" = cuántas veces la había tocado. La tabla de desvío compara el día con sus 30 días activos previos. El goteo de `admin_settings_changed` de `ldap` es ruido del sistema.

## Tres avisos
- No vas a ver qué hizo el sistema de detección ese día, a propósito.
- Algunos días pueden parecerse a casos que ya viste. Decidí cada uno con su ficha, sin buscar coherencia con la vez anterior.
- No hay cupo: no hace falta que salga ninguna proporción determinada de `merece_revision`.
