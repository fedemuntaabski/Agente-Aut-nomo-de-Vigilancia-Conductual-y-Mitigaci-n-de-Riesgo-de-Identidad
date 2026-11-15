# Runbook de la demo (AWS)

La infraestructura está **APAGADA siempre**, salvo en la demo o en pruebas puntuales. Región `us-east-2`, perfil `pfi`.
Los scripts están en `infra/deploy/`; se corren desde la raíz del repo con
`powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\<script>.ps1` (todos aceptan `-DryRun`,
que imprime los comandos AWS sin ejecutarlos). No dependen de `terraform output`.

| Script | Para qué |
|---|---|
| `verificar_bootstrap.ps1` | Primer apply: comprueba por SSM que el `user_data` terminó. |
| `empaquetar_api.ps1` | Arma la release (commit + artefactos) y la sube al bucket de deploy. Imprime el id. |
| `desplegar_api.ps1 -Release <id>` | Instala la release en la EC2 (por SSM) y espera `/health/ready`. |
| `desplegar_frontend.ps1` | Build `--mode aws`, chequeos, `s3 sync` e invalidación de CloudFront. |
| `prender.ps1` / `apagar.ps1` / `estado.ps1` | Operación diaria. |

---

## 1. Primer apply (una sola vez)

1. `cd infra` y `terraform apply -var="instancia_encendida=true"`. La primera vez la instancia tiene que quedar
   **prendida** hasta que termine el bootstrap (si no, el `stopped` inmediato puede cortarlo).
   - Reemplaza la EC2 vieja (vacía), destruye el key pair y las reglas de SSH/acceso directo, y trata de crear
     CloudFront y su política de bucket. **CloudFront va a fallar mientras soporte de AWS no lo habilite: es lo esperado.**
     Lo demás queda creado.
2. `.\infra\deploy\verificar_bootstrap.ps1` (espera hasta 5 min a que SSM la vea). Tiene que dar
   "Bootstrap completo". Si SSM no la ve → sección 2.
3. Cargar los secretos en SSM (`aws ssm put-parameter --overwrite ...`, ver `infra/README.md` §3): claves **nuevas para
   AWS**, distintas de las locales, y `SUPABASE_DB_URL` con el **Session Pooler** (IPv4). La unit los relee en cada arranque.
4. `.\infra\deploy\empaquetar_api.ps1` (aborta si `api/` o los helpers tienen cambios sin commitear) → anotar el id.
5. `.\infra\deploy\desplegar_api.ps1 -Release <id>`. La primera vez instala TensorFlow (varios minutos) y espera hasta
   10 min a que `/health/ready` dé 200 (por `127.0.0.1` dentro de la instancia). Si falla, muestra el log filtrado y no
   deja la release rota como activa.
6. `.\infra\deploy\apagar.ps1` y confirmar "stopped".
7. **Cuando soporte habilite CloudFront:** `terraform apply` de nuevo (con `instancia_encendida=false` por default; crea solo
   la distribución y la política del bucket) y `.\infra\deploy\desplegar_frontend.ps1`.

---

## 2. Plan de contingencia si SSM no ve la instancia

Causas probables: el SCP bloquea SSM, no se pudo adjuntar `AmazonSSMManagedInstanceCore` al rol, o el agente de SSM
todavía no se registró (esperar 5 min). Revisar el rol en la consola (IAM → roles → `pfi-ueba-api-role`) y los eventos
denegados en CloudTrail.

**Ojo, corrección al plan original:** "abrir el 22 con un key pair" **no** se puede hacer sin reemplazar la instancia:
cambiar `key_name` de una `aws_instance` fuerza el reemplazo. Opciones:

- **A (recomendada si todavía no desplegaste nada):** la instancia está vacía, reemplazarla es barato. Agregar en Terraform
  un `aws_key_pair`, `key_name` en la instancia y una regla de entrada al 22 desde tu IP /32; `apply` (reemplaza la EC2);
  conectar por SSH y correr a mano `instalar_release.sh` (sirve igual: baja la release del bucket con el rol de la
  instancia). Después quitar la regla del 22 y el key pair (otro reemplazo, también barato si aún no hay nada valioso).
- **B (instancia ya desplegada, no la reemplaza):** abrir el 22 **por la consola** con una regla de SG desde tu IP /32
  (queda como drift) y entrar con **EC2 Instance Connect** (`aws ec2-instance-connect send-ssh-public-key` +
  `ssh`), sin key pair. Depende de que el SCP/IAM permitan `ec2-instance-connect:SendSSHPublicKey`: **no verificado**.
  Cerrar el 22 al terminar.

En ambos casos los scripts `desplegar_*.ps1`, `estado.ps1` y `verificar_bootstrap.ps1` (que usan SSM) no funcionan.

---

## 3. Una semana antes: ensayo completo

- `prender.ps1` y cronometrar el tiempo hasta `/health/ready`.
- Abrir el dashboard (`https://<cloudfront>`), iniciar sesión, ver usuarios.
- **Agente desde otra red** (por ejemplo hotspot del celular; la facultad solo deja pasar el 443): ver §6.
- Correr el guion de la demo completo, revertir (§7) y `apagar.ps1`.
- Revisar la factura y el gasto contra el presupuesto (hay un Budget de USD 20).
- Renovar lo que caduque (Supabase pausa el plan gratuito por inactividad: si estaba pausado, restaurarlo y probar de nuevo).

## 4. El día anterior

- Chequeos previos (§5).
- Smoke test: `prender.ps1` → health OK → `apagar.ps1` → "stopped". Confirma que Supabase y Upstash responden.
- Confirmar que existe la distribución de CloudFront (`estado.ps1`) y el frontend publicado.

## 5. Chequeos previos (antes de prender)

- [ ] **Supabase no pausado** (plan gratuito). Si está pausado, restaurarlo desde su consola.
- [ ] **Consumo de Upstash** dentro del límite del plan (el dashboard consulta cada 2 s y el agente envía eventos).
- [ ] **`reentrenamiento_automatico=False`** en Redis (`GET /config/reentrenamiento`).
- [ ] **Agent key dada de alta** en Upstash para el host de la demo (`python scripts/manage_agent_key.py alta ...`; ver `--help`).
- [ ] **API local APAGADA**: comparte Redis y Supabase con la de AWS.
- [ ] **Presupuesto y alertas** (Billing → Budgets).
- [ ] `git status` limpio y release desplegada = la que querés mostrar (`estado.ps1`).

## 6. Día de la demo

1. Confirmar §5. Prender **con margen** (≥ 30 min antes): `.\infra\deploy\prender.ps1`. Al terminar imprime la URL del
   dashboard y la del agente, y el aviso de que la instancia quedó prendida.
2. Abrir el dashboard y loguearse (la clave sale del login, no del build).
3. Apuntar el agente (desde la PC de la demo):

   ```powershell
   $env:SCORING_AGENT_KEY = '<key individual del host>'
   python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --api-url https://<cloudfront>/api
   ```

   `--api-url` es el único mecanismo (no hay variable de entorno para la URL). El certificado es el de CloudFront: el
   agente no necesita configuración TLS extra.
4. Actividad de la demo (`python scripts/demo_exfil.py`, opcional `--vpn RU`) y mostrar la curva en el dashboard.
5. Cierre (§7) y **apagar y verificar** (§9).

## 7. Cierre de la demo

1. Detener el agente. `python -m agent.main --revert` (revierte la denegación local; no usa la API).
2. Reset del usuario **con la admin key**: `POST /usuarios/demo-pfi/reset` exige `SCORING_ADMIN_KEY`, y la agent key
   **no** la satisface (el agente no puede hacerlo solo contra la API de AWS):

   ```powershell
   Invoke-RestMethod -Method Post -Uri https://<cloudfront>/api/usuarios/demo-pfi/reset -Headers @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }
   ```
3. Volver los umbrales al default si se modificaron en el dashboard.

## 8. Plan B: todo local en la notebook

Comandos de `DEMO.md` (sección "Arranque mínimo") y documentación de trabajo previa (no incluida) Requiere el `.env` local con
Upstash/Supabase (o `SCORING_FAKE_REDIS=1` para trabajar sin Redis real) y la carpeta `C:\PFI_DEMO\confidencial`.
**Con la API de AWS apagada.**

```bash
# Terminal 1 — API
cd api
uvicorn app.scoring.main:app --port 8001

# Terminal 2 — agente (desde la raíz del repo)
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11

# Terminal 3 — actividad de la demo (desde la raíz del repo)
python scripts/demo_exfil.py            # opcional: --vpn RU

# Terminal 4 — frontend
cd frontend
npm run dev
```

Ensayo previo sin tocar la máquina: `python scripts/ensayo_demo_pep.py`. Cierre: `python -m agent.main --revert`,
`POST /usuarios/demo-pfi/reset`, umbrales al default.

## 9. Apagar y verificar (siempre)

1. `.\infra\deploy\apagar.ps1` → debe decir "Confirmado: la instancia está stopped".
2. `.\infra\deploy\estado.ps1` → "(stopped)".
3. Al día siguiente, mirar Billing: con todo apagado solo cobran EBS + Elastic IP (~USD 6/mes).
4. **Último paso de cada prueba o demo:** `.\infra\deploy\revisar_gastos.ps1` (solo lectura, todas las regiones) → debe terminar en `[VERDE]` (exit 0). Amarillo (1) = recurso suelto de bajo costo; rojo (2) = algo cobra por hora y el script imprime el comando para apagarlo.

## 10. Registro de ensayos contra AWS

- **2026-11-08**, release `20261108-175917-5c36b9d` (ISO + novedad, sin LSTM ni Markov): agente `FEDE-PC-FEDE` → API EC2 con `demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url https://<host>/api`. Alto en el ciclo 1 (score ~61, con piso), crítico en el ciclo 7 (VPN RU, score 97,6): `terminar_y_denegar` cerró `demo_exfil` y denegó `confidencial`; `--revert` restauró la ACL. `motivo` = "Score 100% ISO: menos de 3 dias de historia" (solo existe en el camino `iso`). ~2,8-3 s por evento. Notas: `demo_exfil.py` usa por defecto la API local (pasar `--api-url` y la admin key de Parameter Store en `SCORING_ADMIN_KEY`); con Supabase pausado `manage_agent_key.py alta` escribe en Redis y falla antes de imprimir la key (deshabilitarla a mano); el agente termina también la consola que lanzó `demo_exfil` si su línea de comandos lo contiene.
- **2026-11-08**, misma release, demo del video 3 (Lucía Fernández, `C:\Empresa`): runbook, guion y scripts en `demo/`
  (`demo/README.md`). 3/3 ensayos de 4:15 OK: crítico a 34-40 s del ataque, `terminar_y_denegar` confirmado a 46-49 s,
  sesión de Keycloak cerrada, correo con Gemini enviado, reversión OK (`demo/ensayos.md`). En la EC2 los umbrales
  estaban en 40/60/90 y el correo apagado: `demo/preparar_estado.ps1` los vuelve a 40/70/90 y crítico. Con
  `SCORING_STRICT_AUTH=1`, `POST /eventos` no acepta la admin key: las keys del elenco están en
  `/pfi-ueba/DEMO_AGENT_KEYS`.
