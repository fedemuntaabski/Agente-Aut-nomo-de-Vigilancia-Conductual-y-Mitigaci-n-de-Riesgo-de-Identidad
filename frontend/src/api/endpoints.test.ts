// Cada wrapper de src/api: metodo, path (uid escapado) y body contra una
// respuesta valida minima del endpoint.
import { describe, expect, it, vi } from 'vitest'
import { getAcciones, putAcciones } from './acciones'
import { getAprendizaje, putAprendizaje } from './aprendizaje'
import { getAuditoria } from './auditoria'
import { login } from './auth'
import { getUserEventosRecientes } from './eventosRecientes'
import { getHealth } from './health'
import { getUserHistorial } from './historial'
import { getNotificaciones, putNotificaciones } from './notificaciones'
import { getReentrenamiento, putReentrenamiento } from './reentrenamiento'
import { getReentrenamientoLog, postReentrenamientoLog } from './reentrenamientoLog'
import { getUserScore } from './scoring'
import { getUmbrales, putUmbrales } from './umbrales'
import { deleteUsuario, getUsuarios } from './usuarios'
import { getUsuariosHistorial } from './usuariosHistorial'

const UID = 'host-1/juan pérez'
const UID_ESC = encodeURIComponent(UID)

const UMBRALES = { bajo: [0, 40], medio: [40, 70], alto: [70, 90], critico: [90, 101] } as Record<string, [number, number]>
const ACCIONES = { bajo: 'alertar', medio: 'alertar', alto: 'alertar', critico: 'terminar_y_denegar' } as const
const REENTRENAMIENTO = { periodo_dias: 7, reentrenamiento_automatico: false, ventana_horaria: null, nota: '' }
const NOTIF = { emails_admin: ['a@b.c'], notif_niveles: { alto: true } }
const LOG_IN = { fecha: '2026-10-08', cantidad_eventos: 10, variacion_metrica: 'x' }
const SCORE = {
  uid: UID,
  risk_score_hibrido: 55,
  nivel_sugerido: 'medio',
  cobertura: 'parcial',
  accion_sugerida: 'alertar',
  accion_id: 'alertar',
  en_aprendizaje: false,
  total_events: 30,
  umbral_aprendizaje: 20,
}

type Caso = [nombre: string, llamar: () => Promise<unknown>, metodo: string, path: string, body: unknown, resp: unknown]

const CASOS: Caso[] = [
  ['getAcciones', () => getAcciones(), 'GET', '/config/acciones', undefined, ACCIONES],
  ['putAcciones', () => putAcciones(ACCIONES), 'PUT', '/config/acciones', ACCIONES, ACCIONES],
  ['getAprendizaje', () => getAprendizaje(), 'GET', '/config/aprendizaje', undefined, { umbral_usuario_nuevo_total_events: 20 }],
  ['putAprendizaje', () => putAprendizaje(30), 'PUT', '/config/aprendizaje', { umbral_usuario_nuevo_total_events: 30 }, { umbral_usuario_nuevo_total_events: 30 }],
  ['getAuditoria', () => getAuditoria(), 'GET', '/config/auditoria', undefined, { items: [], postgres_ok: true }],
  ['login', () => login('admin', 'pw'), 'POST', '/auth/login', { username: 'admin', password: 'pw' }, { role: 'admin', api_key: 'k' }],
  ['getUserEventosRecientes', () => getUserEventosRecientes(UID), 'GET', `/usuarios/${UID_ESC}/eventos-recientes`, undefined, { uid: UID, items: [] }],
  ['getHealth', () => getHealth(), 'GET', '/health', undefined, { status: 'healthy', artefactos_cargados: true, redis_ok: true, detalle: {} }],
  ['getUserHistorial', () => getUserHistorial(UID), 'GET', `/usuarios/${UID_ESC}/historial`, undefined, { uid: UID, items: [] }],
  ['getNotificaciones', () => getNotificaciones(), 'GET', '/config/notificaciones', undefined, NOTIF],
  ['putNotificaciones', () => putNotificaciones(NOTIF), 'PUT', '/config/notificaciones', NOTIF, NOTIF],
  ['getReentrenamiento', () => getReentrenamiento(), 'GET', '/config/reentrenamiento', undefined, REENTRENAMIENTO],
  ['putReentrenamiento', () => putReentrenamiento(14, '02:00-05:00'), 'PUT', '/config/reentrenamiento', { periodo_dias: 14, ventana_horaria: '02:00-05:00' }, REENTRENAMIENTO],
  ['getReentrenamientoLog', () => getReentrenamientoLog(), 'GET', '/config/reentrenamiento-log', undefined, { items: [], postgres_ok: false }],
  ['postReentrenamientoLog', () => postReentrenamientoLog(LOG_IN), 'POST', '/config/reentrenamiento-log', LOG_IN, LOG_IN],
  ['getUserScore', () => getUserScore(UID), 'GET', `/usuarios/${UID_ESC}/score`, undefined, SCORE],
  ['getUmbrales', () => getUmbrales(), 'GET', '/config/umbrales', undefined, UMBRALES],
  ['putUmbrales', () => putUmbrales(UMBRALES), 'PUT', '/config/umbrales', UMBRALES, UMBRALES],
  ['getUsuarios', () => getUsuarios({ limit: 50, offset: 100 }), 'GET', '/usuarios?limit=50&offset=100', undefined, { items: [], total: 0, limit: 50, offset: 100 }],
  ['getUsuariosHistorial', () => getUsuariosHistorial(), 'GET', '/usuarios/historial', undefined, { items: [{ uid: 'a' }], total: 1, postgres_ok: true }],
]

describe('wrappers de src/api', () => {
  it.each(CASOS)('%s', async (_nombre, llamar, metodo, path, body, resp) => {
    const f = vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify(resp), { status: 200 }))
    vi.stubGlobal('fetch', f)
    await expect(llamar()).resolves.toEqual(resp)
    const [url, init] = f.mock.calls[0]
    expect(url).toBe(`http://api.test${path}`)
    expect(init?.method ?? 'GET').toBe(metodo)
    expect(init?.body === undefined ? undefined : JSON.parse(init.body as string)).toEqual(body)
  })

  it('deleteUsuario', async () => {
    const f = vi.fn<typeof fetch>().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', f)
    await deleteUsuario(UID)
    expect(f.mock.calls[0][0]).toBe(`http://api.test/usuarios/${UID_ESC}`)
    expect(f.mock.calls[0][1]?.method).toBe('DELETE')
  })
})
