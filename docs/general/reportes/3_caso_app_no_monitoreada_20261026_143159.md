================================================================
  REPORTE DE AUDITORIA - ESCENA 3: acceso a app fuera del inventario vigilado
================================================================

## 1. Identificacion
  escena:              3/6 - acceso a app fuera del inventario vigilado
  comando del script:  scripts/caso_app_no_monitoreada.py --api-url https://3-147-149-208.sslip.io/api --no-abrir-navegador
  uid:                 demo-canal-no-monitoreado
  comando del agente:  no verificado en esta corrida (comando sugerido impreso: "python -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement --allow-admin-key")
  inicio:              14:31:59
  fin:                 14:33:07
  duracion:            01:08

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra https://3-147-149-208.sslip.io/api)
  redis_modo durante la corrida: real  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): no  (fuente: GET /usuarios/demo-canal-no-monitoreado/eventos-recientes: 30 -> 30 eventos)

## 3. Secuencia de niveles observada
    14:32:03  nivel=alto     score=71.3   accion_id=alertar

## 4. Accion(es) disparada(s)
    14:32:03  nivel=alto     accion_id=alertar
  enforcement real vs dry-run: no verificado en esta corrida

## 5. Notificaciones
  notif_niveles vigente: {'bajo': False, 'medio': False, 'alto': False, 'critico': False}  (fuente: GET /config/notificaciones al cierre)
  --no-notify:            no
  email disparado:        no deberia (ningun nivel en True)

## 6. Limpieza
  reset uid: POST /usuarios/demo-canal-no-monitoreado/reset ejecutado - verificado OK  (fuente: GET /usuarios/demo-canal-no-monitoreado/score -> 404 tras reset)
  overrides pais/IP: no aplica a esta escena
  ACL carpeta: no aplica a esta escena

## 7. Anomalias
  - agente no genero eventos nuevos durante la corrida (eventos-recientes: 30 -> 30, sin crecer)
================================================================
