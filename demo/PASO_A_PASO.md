# Paso a paso para grabar el video 3

Hoja para imprimir. Todo se corre en **PowerShell, desde la raíz del repo**. Detalle y explicaciones en
[`README.md`](README.md); frases completas en [`guion_demo.md`](guion_demo.md).

**F** = Federico (maneja la PC) · **S** = Santiago (narra)

---

## A. Una vez, antes del día de grabación (~30 min)

- [ ] Hacer un ensayo completo **con navegador** siguiendo la parte C, sin grabar, para confirmar dos cosas que no se
      pudieron verificar sin pantalla:
  - [ ] al recargar la pestaña de Keycloak de Lucía y volver a entrar, ¿pide configurar un código (OTP)? Si no lo pide,
        en la toma real se corta en la pantalla de login;
  - [ ] ¿llega el correo «[UEBA] lucia.fernandez nivel=critico…» a Gmail? ¿Cuánto tarda?
- [ ] Armar en OBS las dos escenas: **«Lado a lado»** (navegador a la izquierda, escritorio a la derecha) y
      **«Navegador completo»**. 1920×1080.
- [ ] Al terminar: `.\infra\deploy\apagar.ps1`

## B. El día de grabación: preparación (~15 min)

| # | Qué hacer | Qué tiene que decir |
|---|---|---|
| 1 | Cerrar todo lo que lance procesos solo (IDE, asistentes, actualizadores, Teams). Activar el modo Concentración de Windows. Ocultar la barra de tareas | — |
| 2 | `.\infra\deploy\prender.ps1` | `/health/ready por HTTPS: 200`. Anotar la URL `https://…sslip.io` |
| 3 | `.\demo\preparar_estado.ps1` (tarda ~4,5 min) | `Todo en bajo` |
| 4 | Abrir **otra** ventana de PowerShell en la raíz del repo → `.\demo\iniciar_agente.ps1`. Dejarla abierta, fuera de cuadro | `login_successful -> ... nivel=bajo` |
| 5 | `.\demo\verificar.ps1 -MostrarPassword` | `Todo listo para grabar`. Anotar la contraseña de Lucía |
| 6 | Abrir las ventanas (ver abajo) | — |
| 7 | (Opcional, fuera de cuadro) otra ventana: `.\demo\monitor.ps1` | Muestra cada cambio de nivel con los segundos |

**Ventanas abiertas antes de grabar:**

- Navegador, pestaña 1: dashboard (URL del paso 2), logueado como admin, en la **lista de usuarios**.
- Pestaña 2: `https://…sslip.io/auth/realms/ueba-demo/account` logueado como **lucia.fernandez** (contraseña del
  paso 5).
- Pestaña 3: Gmail del administrador.
- Explorador de archivos en `C:\Empresa\Administracion`.
- Consola de PowerShell en la raíz del repo, con la letra grande (≥ 18 pt).

⏱ **Grabar dentro de los 15 min del paso 3.** Si se pasa: `.\demo\verificar.ps1 -Latido`.

## C. Durante la grabación (4:15)

| Tiempo | F hace | S / F dice (resumen) |
|---|---|---|
| 0:00 | Muestra la lista de usuarios, todos en verde; pasa el mouse por Lucía | **S:** el administrador de una PyME de 75 equipos; todo en verde; seguimos a Lucía |
| 0:25 | Abre `Proveedores\Pagos noviembre.csv` con el Bloc de notas, agrega una línea, **guarda** | **F:** Lucía trabaja como siempre |
| 0:45 | Cierra el Bloc de notas. Entra al detalle de Lucía: sigue en bajo | **S:** solo metadatos; el sistema ya conoce su rutina |
| 1:05 | En la consola: **`.\demo\atacar.ps1`** | **F:** alguien tiene la contraseña de Lucía y va a Sueldos 2026 |
| 1:15 | Muestra la ventana «Copiando archivos» y el puntaje que sube en el dashboard | **S:** para el antivirus no es malware; es un usuario válido |
| 1:30 | La ventana dice «Conectando con servidor externo (RU)» | **F:** sale por otro país; Lucía está en Buenos Aires |
| 1:40 | Dashboard: Lucía en **rojo**. La ventana del ataque **se cierra sola** | **S:** se disparó a crítico; la ventana se cerró sola |
| 1:55 | Explorador: doble clic en `Sueldos 2026` → **Acceso denegado**. Detalle: acción confirmada | **F:** nadie tocó nada; la API decidió y el agente aplicó |
| 2:15 | Pestaña Keycloak: **recargar** → pide login (y el código, si el ensayo de la parte A lo mostró) | **S:** también le cerró la sesión en el sistema de identidad |
| 2:30 | Pestaña Gmail: abre el correo | **F:** al administrador le llega qué pasó, explicado |
| 2:40 | Escena «Navegador completo». «Por qué pasó esto»: **En resumen** y **Cómo evolucionó el riesgo** | **S:** no es una caja negra |
| 3:05 | **Señales que se desviaron** y **Acción** | **F:** dos países el mismo día; actividad que no es la suya |
| 3:30 | Detalle de Lucía, eventos recientes: el primer acceso a Sueldos 2026 y la acción del agente | **S:** todo queda registrado |
| 3:45 | Escena «Lado a lado». En la consola: **`.\demo\revertir.ps1`** → abre `Sueldos 2026`, se ven los archivos | **F:** si fue falsa alarma, se deshace con un comando |
| 4:00 | Vuelve a la lista de usuarios | **S:** cierre: detecta, responde en segundos sin analista, explica |
| 4:15 | **Fin** | |

**Si algo se desvía:**

- El nivel puede pasar por **medio** o por **alto** antes del crítico: decir «se disparó», sin nombrar cada nivel.
- A las 1:50 no hay crítico → estirar con la frase del antivirus; el ataque hace un ciclo más y llega igual.
- El correo no está a las 2:30 → seguir con «Por qué pasó esto» y volver a Gmail antes de revertir.
- Vamos atrasados a las 3:45 → saltear la fila de 3:30.
- **No decir «regla de piso»**: en esta demo no se activa.
- Después del crítico, el nivel puede bajar a **alto**: «sigue en riesgo alto hasta que alguien lo revise».

**Versión de ~4:35** (con el cierre de 10 s ya grabado, el video queda en ~4:45, dentro de los 5 min). La parte
automática no cambia: el ataque se lanza igual a las **1:05** y el crítico llega solo a ~1:40. Los 20 s extra se
agregan después, donde hay algo para mirar:

| Dónde | Extra | Qué agregar |
|---|---|---|
| 2:15 Keycloak | +10 s | Volver a entrar con la contraseña de Lucía y mostrar el pedido del código (si apareció en el ensayo de la parte A) |
| 2:40 «Por qué pasó esto» | +10 s | Recorrer el gráfico «Cómo evolucionó el riesgo»: semanas en bajo y el salto de hoy |

Con eso la reversión pasa a las **4:05** y el cierre a las **4:20 – 4:35**.

## D. Para repetir la toma (~5 min)

1. `.\demo\reset_toma.ps1` (detiene el agente solo) → `Listo para otra toma`
2. En la ventana del agente: `.\demo\iniciar_agente.ps1`
3. Volver a loguear a Lucía en la pestaña de Keycloak (el reset le cerró la sesión)
4. Explorador de vuelta en `C:\Empresa\Administracion`; dashboard en la lista de usuarios
5. Grabar de nuevo desde 0:00

## E. Al terminar (siempre)

- [ ] Ctrl+C en la ventana del agente
- [ ] `.\demo\revertir.ps1` (por si la carpeta quedó bloqueada)
- [ ] `.\infra\deploy\apagar.ps1` → `Confirmado: la instancia esta stopped`
- [ ] `.\infra\deploy\revisar_gastos.ps1` → `[VERDE]`

## Si AWS falla

Ver «Plan B» en [`README.md`](README.md): la misma demo contra la API local, con
`$env:SCORING_TERCER_MODELO = 'iso'` antes de levantarla. Sin Keycloak. **No ensayado todavía.**
