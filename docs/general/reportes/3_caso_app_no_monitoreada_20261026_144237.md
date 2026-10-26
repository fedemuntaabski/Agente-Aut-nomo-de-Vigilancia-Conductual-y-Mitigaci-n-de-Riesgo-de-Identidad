================================================================
  REPORTE DE AUDITORIA - ESCENA 3: acceso a app fuera del inventario vigilado
================================================================

## 1. Identificacion
  escena:              3/6 - acceso a app fuera del inventario vigilado
  comando del script:  scripts/caso_app_no_monitoreada.py --api-url http://127.0.0.1:8001 --no-abrir-navegador
  uid:                 demo-canal-no-monitoreado
  comando del agente:  no verificado en esta corrida (comando sugerido impreso: "python -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement --allow-admin-key")
  inicio:              14:42:37
  fin:                 14:43:44
  duracion:            01:06

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra http://127.0.0.1:8001)
  redis_modo durante la corrida: fake  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): si  (fuente: GET /usuarios/demo-canal-no-monitoreado/eventos-recientes: 1 -> 14 eventos)

## 3. Secuencia de niveles observada
    14:42:39  nivel=bajo     score=35.3   accion_id=alertar
    14:42:56  nivel=medio    score=40.3   accion_id=alertar

## 4. Accion(es) disparada(s)
    14:42:39  nivel=bajo     accion_id=alertar
    14:42:56  nivel=medio    accion_id=alertar
  enforcement real vs dry-run: no verificado en esta corrida

## 5. Notificaciones
  notif_niveles vigente: {'bajo': False, 'medio': True, 'alto': False, 'critico': False}  (fuente: GET /config/notificaciones al cierre)
  --no-notify:            no
  email disparado:        posible (niveles ['medio'] con notif_niveles=True) - no verificado en esta corrida

## 6. Limpieza
  reset uid: POST /usuarios/demo-canal-no-monitoreado/reset ejecutado - verificado OK  (fuente: GET /usuarios/demo-canal-no-monitoreado/score -> 404 tras reset)
  overrides pais/IP: no aplica a esta escena
  ACL carpeta: no aplica a esta escena

## 7. Anomalias
  (ninguna)
================================================================
