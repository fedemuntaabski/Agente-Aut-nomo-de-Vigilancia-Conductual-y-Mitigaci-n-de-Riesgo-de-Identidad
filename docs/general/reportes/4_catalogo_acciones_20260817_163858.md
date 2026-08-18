================================================================
  REPORTE DE AUDITORIA - ESCENA 4: catalogo completo de 6 acciones
================================================================

## 1. Identificacion
  escena:              4/6 - catalogo completo de 6 acciones
  comando del script:  scripts/catalogo_acciones.py --api-url http://127.0.0.1:8001 --no-notify
  uid:                 catalogo-acciones-demo
  comando del agente:  no verificado en esta corrida (comando sugerido impreso: "python -m agent.main --uid catalogo-acciones-demo --watch-dir C:\PFI_DEMO\confidencial --hora-simulada 11 --dry-run-enforcement")
  inicio:              16:38:58
  fin:                 16:39:57
  duracion:            00:59

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra http://127.0.0.1:8001)
  redis_modo durante la corrida: real  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): no verificado en esta corrida

## 3. Secuencia de niveles observada
  [pasada 1]
    16:38:59  nivel=medio    score=60.8   accion_id=suspender_proceso
    16:39:01  nivel=bajo     score=25.8   accion_id=alertar
    16:39:04  nivel=medio    score=43.9   accion_id=alertar
    16:39:21  nivel=critico  score=97.8   accion_id=denegar_carpeta
  [pasada 2]
    16:39:28  nivel=medio    score=60.8   accion_id=notificar_admin
    16:39:29  nivel=bajo     score=22.5   accion_id=alertar
    16:39:33  nivel=medio    score=43.9   accion_id=notificar_admin
    16:39:51  nivel=critico  score=97.8   accion_id=denegar_carpeta

## 4. Accion(es) disparada(s)
    16:38:59  nivel=medio    accion_id=suspender_proceso
    16:39:01  nivel=bajo     accion_id=alertar
    16:39:04  nivel=medio    accion_id=alertar
    16:39:21  nivel=critico  accion_id=denegar_carpeta
    16:39:28  nivel=medio    accion_id=notificar_admin
    16:39:29  nivel=bajo     accion_id=alertar
    16:39:33  nivel=medio    accion_id=notificar_admin
    16:39:51  nivel=critico  accion_id=denegar_carpeta
  enforcement real vs dry-run: no verificado en esta corrida

## 5. Notificaciones
  notif_niveles vigente: {'bajo': False, 'medio': True, 'alto': False, 'critico': False}  (fuente: GET /config/notificaciones al cierre)
  --no-notify:            si
  email disparado:        no deberia (notif_niveles desactivado durante la corrida)

## 6. Limpieza
  reset uid (pasada 1): POST /usuarios/catalogo-acciones-demo/reset ejecutado - verificado OK  (fuente: GET /usuarios/catalogo-acciones-demo/score -> 404 tras reset)
  reset uid (pasada 2): POST /usuarios/catalogo-acciones-demo/reset ejecutado - verificado OK  (fuente: GET /usuarios/catalogo-acciones-demo/score -> 404 tras reset)
  overrides pais/IP: revertido - verificado OK  (fuente: country_override.txt.exists() or islocalip_override.txt.exists() = False)
  config acciones: restaurado tras la corrida - verificado OK  (fuente: GET /config/acciones coincide con el original)
  notif_niveles: restaurado tras la corrida - verificado OK  (fuente: GET /config/notificaciones coincide con el original)
  ACL carpeta: sin restriccion DENY detectada (esperado, dry-run-enforcement) - verificado OK  (fuente: os.scandir(C:\PFI_DEMO\confidencial))

## 7. Anomalias
  (ninguna)
================================================================
