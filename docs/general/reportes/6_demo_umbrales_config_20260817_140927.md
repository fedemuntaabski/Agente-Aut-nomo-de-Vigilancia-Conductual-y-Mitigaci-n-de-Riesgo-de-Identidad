================================================================
  REPORTE DE AUDITORIA - ESCENA 6: umbrales configurables
================================================================

## 1. Identificacion
  escena:              6/6 - umbrales configurables
  uid:                 no aplica a esta escena
  comando del agente:  no aplica a esta escena
  inicio:              14:09:27
  fin:                 14:10:11
  duracion:            00:44

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra http://127.0.0.1:8001)
  redis_modo durante la corrida: real  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): no verificado en esta corrida

## 3. Secuencia de niveles observada
  no aplica a esta escena

## 4. Accion(es) disparada(s)
  no aplica a esta escena
  enforcement real vs dry-run: no verificado en esta corrida

## 5. Notificaciones
  no aplica a esta escena

## 6. Limpieza
  no aplica a esta escena

## 7. Anomalias
  (ninguna)
================================================================
