# Guion — video 3: la demo (4:15, máximo 4:30)

Dos voces: **Santiago** (S) cuenta la historia y el negocio; **Federico** (F) maneja la PC y cuenta lo que se ve.
Tiempos medidos en los ensayos contra AWS (`ensayos.md`): desde que se lanza el ataque, el nivel pasa a **crítico en
34-40 s** y el agente **actúa a los 46-49 s**. Cada evento tarda ~3-4 s en la nube: por eso el ataque tiene pausas, y
la narración está pensada para cubrirlas (ningún silencio de más de 5 s).

Antes de "grabar": checklist de `README.md` completo, Lucía en bajo, sesión de Lucía abierta en Keycloak,
`monitor.ps1` en el monitor de afuera.

| Tiempo | En pantalla | Quién | Frase sugerida |
|---|---|---|---|
| **0:00 – 0:25** | Dashboard, lista de usuarios: 7 personas, todas en **bajo** (verde). Pasar el mouse por Lucía Fernández | S | «Esto es lo que ve todos los días el administrador de una PyME de 75 equipos. Cada persona tiene un nivel de riesgo que UMBRAL calcula solo, en tiempo real. Hoy está todo en verde. Vamos a seguir a Lucía, de Administración.» |
| **0:25 – 0:45** | Lado a lado. F abre `C:\Empresa\Administracion\Proveedores\Pagos noviembre.csv` con el Bloc de notas, agrega una línea, guarda | F | «Esta es la compu de Lucía. Trabaja como siempre: abre la planilla de pagos a proveedores, carga una factura y guarda.» |
| **0:45 – 1:05** | F cierra el Bloc de notas. Dashboard: entrar al detalle de Lucía, sigue en **bajo**; eventos recientes con lo que acaba de hacer | S | «El agente que corre en la PC no mira el contenido de nada: solo manda metadatos, qué programa se abrió, qué archivo cambió, desde dónde. Y el sistema ya aprendió cómo trabaja Lucía, así que esto es normal: sigue en bajo.» |
| **1:05 – 1:15** | F, en la consola: `.\demo\atacar.ps1`. Se abre la ventana «Copiando archivos – Sueldos 2026» | F | «Ahora imaginen que alguien consiguió la contraseña de Lucía. Entra con su sesión y va directo a una carpeta que ella nunca usó: Sueldos 2026.» |
| **1:15 – 1:30** | Ventana del ataque: «Empaquetando… Agregando registros… Subiendo paquete…». Dashboard: el puntaje empieza a subir (a veces pasa a **medio**) | S | «Empaqueta liquidaciones y legajos, los sube y borra los rastros. Para el antivirus esto no es malware: son archivos copiados por un usuario válido, con su contraseña. Justamente eso es lo difícil de ver.» |
| **1:30 – 1:40** | Ventana del ataque: «Conectando con servidor externo (RU)…» | F | «Y ahora la sesión de Lucía sale por un servidor de otro país. Lucía está en Buenos Aires.» |
| **1:40 – 1:55** | Dashboard: Lucía salta a **alto / crítico** (rojo), puntaje ~90-94. La ventana del ataque **desaparece sola** | S | «Ahí está. Mismo día, dos países, una carpeta nueva y un volumen de archivos que no tiene nada que ver con su rutina: crítico. Y miren la ventana del ataque: se cerró sola.» |
| **1:55 – 2:15** | Explorador: doble clic en `Sueldos 2026` → **Acceso denegado**. Detalle de Lucía: acción `terminar_y_denegar`, confirmada por el agente | F | «El agente cortó el proceso y bloqueó la carpeta. Nadie tocó nada: la API decidió el nivel y el agente lo aplicó en la PC, en segundos.» |
| **2:15 – 2:30** | Pestaña de Keycloak de Lucía: recargar → pantalla de inicio de sesión (si en el ensayo con navegador aparece el pedido de código, mostrarlo al reingresar) | S | «Y no solo en la PC: UMBRAL le avisó al sistema de identidad de la empresa, que cerró la sesión de Lucía. Para volver a entrar le va a pedir un segundo factor.» |
| **2:30 – 2:40** | Gmail del administrador: correo «[UEBA] lucia.fernandez nivel=critico…», abrirlo | F | «Y al administrador le llega esto: qué pasó, con quién, a qué hora y qué se hizo, explicado en castellano.» |
| **2:40 – 3:05** | Dashboard: «Por qué pasó esto» de Lucía → **En resumen** y **Cómo evolucionó el riesgo** | S | «Ahora, ¿por qué confiar en esto? Porque el sistema no es una caja negra. Acá el administrador ve en una línea qué pasó, y cómo el riesgo de Lucía estuvo bajo durante semanas y se disparó hoy.» |
| **3:05 – 3:30** | **Señales que se desviaron**: países distintos en el día (la más alta, muy por encima de lo habitual) y tipos de actividad distintos. **Acción** | F | «Y estas son las señales que se salieron de lo normal: dos países en el mismo día, algo que en la historia de Lucía no pasó nunca, y una mezcla de actividad que no es la suya. Cada alerta viene con su porqué.» |
| **3:30 – 3:45** | Detalle de Lucía: eventos recientes — el `envio_parte01.zip` con «primer acceso a carpeta vigilada Administracion/Sueldos 2026» y la acción confirmada por el agente. (Si da el tiempo: `/auditoria`) | S | «Y evento por evento: acá el primer acceso a Sueldos 2026, una carpeta que Lucía nunca había tocado, y qué ejecutó el agente y cuándo. Todo queda registrado para que el analista revise con calma.» |
| **3:45 – 4:00** | F, en la consola: `.\demo\revertir.ps1` → «"Sueldos 2026" disponible otra vez». Explorador: abrir la carpeta, se ven los archivos | F | «Y si fue una falsa alarma, se deshace con un comando: la carpeta vuelve a estar disponible y Lucía sigue trabajando.» |
| **4:00 – 4:15** | Volver a la lista de usuarios del dashboard | S | «Eso es UMBRAL: detecta lo que una contraseña robada no deja ver, responde en segundos sin un analista mirando la pantalla y explica cada decisión. Pensado para una PyME que no tiene un equipo de seguridad.» |

## Notas para los narradores

- **No decir «regla de piso»** en esta demo: en estas tomas el nivel sale del puntaje, no del piso (ver `README.md`).
- El salto puede ser **bajo → medio → crítico** o **bajo → alto → crítico** (en el ensayo 1 se vio alto 7 s; en el
  2, medio y después crítico directo). La frase de 1:40 sirve para los dos casos: decir «se disparó» en vez de
  nombrar cada nivel.
- A los ~25 s del crítico el puntaje baja a ~89 (alto) por los eventos que siguen llegando. Si se ve en «Por qué pasó
  esto», decir: «sigue en riesgo alto hasta que alguien lo revise».
- Si el crítico tarda (el monitor no lo muestra a 1:50), estirar 1:30-1:40 con la frase del antivirus; el ataque
  sigue un ciclo más y llega igual.
- El correo puede tardar unos segundos más en Gmail: si no está a las 2:30, pasar a «Por qué pasó esto» y volver a
  Gmail antes de la reversión.
- Corte de duración: si a las 3:45 vamos atrasados, saltear la fila de 3:30 (auditoría).
