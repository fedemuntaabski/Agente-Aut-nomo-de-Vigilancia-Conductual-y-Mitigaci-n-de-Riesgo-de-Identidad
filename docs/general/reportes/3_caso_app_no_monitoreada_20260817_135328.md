================================================================
  REPORTE DE AUDITORIA - ESCENA 3: acceso a app fuera del inventario vigilado
================================================================

## 1. Identificacion
  escena:              3/6 - acceso a app fuera del inventario vigilado
  uid:                 demo-canal-no-monitoreado
  comando del agente:  no verificado en esta corrida (comando sugerido impreso: "python -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement")
  inicio:              13:53:28
  fin:                 13:54:46
  duracion:            01:17

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra http://127.0.0.1:8001)
  redis_modo durante la corrida: real  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): si  (fuente: GET /usuarios/demo-canal-no-monitoreado/eventos-recientes: 2 -> 5 eventos)

## 3. Secuencia de niveles observada
    13:53:39  nivel=alto     score=70.3   accion_id=alertar

## 4. Accion(es) disparada(s)
    13:53:39  nivel=alto     accion_id=alertar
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
  (ninguna)
================================================================
