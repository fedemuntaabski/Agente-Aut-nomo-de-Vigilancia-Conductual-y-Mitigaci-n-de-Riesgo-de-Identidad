// Esquemas Zod (fuera del alcance de cobertura declarado, src/types, pero son
// el contrato que el cliente HTTP aplica a cada respuesta de la API).
import { describe, expect, it } from 'vitest'
import {
  AccionesConfigSchema,
  derivarNivelOrden,
  EventoScoreOutSchema,
  HealthStatusSchema,
  LoginOutSchema,
  UmbralesConfigSchema,
  UmbralesConfigWithRulesSchema,
  UsuariosListOutSchema,
} from './schemas'

const USUARIO = {
  uid: 'a',
  risk_score_hibrido: 42.5,
  nivel_sugerido: 'medio',
  cobertura: 'completa',
  accion_sugerida: 'alertar',
  ultima_actividad: '2026-10-08T10:00:00',
  en_aprendizaje: false,
  total_events: 120,
  umbral_aprendizaje: 20,
}

const SCORE = {
  uid: 'a',
  risk_score_hibrido: null,
  nivel_sugerido: null,
  cobertura: 'sin_score',
  accion_sugerida: 'alertar',
  accion_id: null,
  explicacion: [{ feature: 'n_events', z_score: 2.1, direccion: 'por_encima' }],
  en_aprendizaje: true,
  total_events: 3,
  umbral_aprendizaje: 20,
  last_confirmacion_detalle: ['C:\\demo\\x'],
}

const UMBRALES = { bajo: [0, 40], medio: [40, 70], alto: [70, 90], critico: [90, 101] }

describe('respuestas validas de la API', () => {
  it.each([
    ['UsuariosListOut', UsuariosListOutSchema, { items: [USUARIO], total: 1, limit: 50, offset: 0 }],
    ['EventoScoreOut sin score', EventoScoreOutSchema, SCORE],
    ['HealthStatus', HealthStatusSchema, { status: 'degraded', artefactos_cargados: true, redis_ok: false, detalle: { redis: false } }],
    ['LoginOut operador sin key', LoginOutSchema, { role: 'operador', api_key: null }],
    ['UmbralesConfig 4 niveles', UmbralesConfigSchema, UMBRALES],
    ['AccionesConfig', AccionesConfigSchema, { bajo: 'alertar', medio: 'alertar', alto: 'alertar', critico: 'terminar_y_denegar' }],
  ] as const)('%s', (_n, schema, data) => {
    expect(schema.safeParse(data).success).toBe(true)
  })
})

describe('respuestas invalidas', () => {
  const { uid: _uid, ...sinUid } = USUARIO
  it.each([
    ['falta un campo requerido', UsuariosListOutSchema, { items: [sinUid], total: 1, limit: 50, offset: 0 }],
    ['tipo erroneo', UsuariosListOutSchema, { items: [{ ...USUARIO, total_events: '120' }], total: 1, limit: 50, offset: 0 }],
    ['cobertura fuera del enum', EventoScoreOutSchema, { ...SCORE, cobertura: 'total' }],
    ['direccion fuera del enum', EventoScoreOutSchema, { ...SCORE, explicacion: [{ feature: 'x', z_score: 1, direccion: 'arriba' }] }],
    ['rol desconocido', LoginOutSchema, { role: 'root', api_key: 'k' }],
    ['2 niveles', UmbralesConfigSchema, { bajo: [0, 50], alto: [50, 100] }],
    ['7 niveles', UmbralesConfigSchema, Object.fromEntries([...Array(7).keys()].map((i) => [`n${i}`, [i, i + 1]]))],
    ['rango que no es tupla', UmbralesConfigSchema, { ...UMBRALES, alto: [70] }],
    ['accion fuera del catalogo', AccionesConfigSchema, { bajo: 'alertar', medio: 'alertar', critico: 'requerir_mfa' }],
  ] as const)('%s', (_n, schema, data) => {
    expect(schema.safeParse(data).success).toBe(false)
  })
})

describe('reglas de umbrales del cliente', () => {
  const mensajes = (data: unknown) => {
    const r = UmbralesConfigWithRulesSchema.safeParse(data)
    return r.success ? [] : r.error.issues.map((i) => i.message)
  }

  it('orden derivado por limite inferior, no por nombre', () => {
    expect(derivarNivelOrden({ z: [70, 100], a: [0, 30], m: [30, 70] })).toEqual(['a', 'm', 'z'])
  })

  it('config vigente pasa', () => {
    expect(mensajes(UMBRALES)).toEqual([])
  })

  it('detecta inicio != 0, rango invertido, hueco y techo < 100', () => {
    const errores = mensajes({ bajo: [5, 40], medio: [40, 30], alto: [45, 90] })
    expect(errores).toContain('El primer nivel debe empezar en 0.')
    expect(errores.some((m) => m.startsWith('Rango inválido en Medio'))).toBe(true)
    expect(errores.some((m) => m.startsWith('Los rangos deben ser contiguos'))).toBe(true)
    expect(errores).toContain('El último nivel debe llegar hasta 100 o más.')
  })
})
