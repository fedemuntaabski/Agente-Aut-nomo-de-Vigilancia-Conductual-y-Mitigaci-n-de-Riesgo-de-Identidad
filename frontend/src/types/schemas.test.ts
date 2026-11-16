import { describe, expect, it } from 'vitest'
import {
  EventoScoreOutSchema,
  UmbralesConfigSchema,
  UmbralesConfigWithRulesSchema,
  UsuariosListOutSchema,
  derivarNivelOrden,
} from './schemas'
import score from '../test/fixtures/score.json'
import usuarios from '../test/fixtures/usuarios.json'
import umbrales from '../test/fixtures/umbrales.json'

// Fixtures: respuestas reales de la API (TestClient, camino por defecto, 40 eventos reales de CLUE).
describe('esquemas zod contra respuestas reales de la API', () => {
  it('GET /usuarios/{uid}/score', () => {
    expect(EventoScoreOutSchema.parse(score).uid).toBe(score.uid)
    const sinCobertura: Record<string, unknown> = { ...score }
    delete sinCobertura.cobertura
    expect(EventoScoreOutSchema.safeParse(sinCobertura).success).toBe(false)
    expect(EventoScoreOutSchema.safeParse({ ...score, cobertura: 'otra' }).success).toBe(false)
  })

  it('GET /usuarios', () => {
    expect(UsuariosListOutSchema.parse(usuarios).items.length).toBe(usuarios.items.length)
    const sinTotal: Record<string, unknown> = { ...usuarios }
    delete sinTotal.total
    expect(UsuariosListOutSchema.safeParse(sinTotal).success).toBe(false)
  })

  it('GET /config/umbrales pasa las reglas y deriva el orden por limite inferior', () => {
    expect(UmbralesConfigWithRulesSchema.safeParse(umbrales).success).toBe(true)
    expect(derivarNivelOrden(umbrales as Record<string, [number, number]>)).toEqual(['bajo', 'medio', 'alto', 'critico'])
  })
})

describe('reglas de umbrales', () => {
  const ok = { bajo: [0, 40], medio: [40, 70], alto: [70, 90], critico: [90, 100.0001] }
  const errores = (data: unknown) => {
    const r = UmbralesConfigWithRulesSchema.safeParse(data)
    return r.success ? [] : r.error.issues.map((i) => i.message)
  }

  it('acepta entre 3 y 6 niveles', () => {
    expect(UmbralesConfigSchema.safeParse({ a: [0, 50], b: [50, 101] }).success).toBe(false)
    expect(errores(ok)).toEqual([])
  })

  it('rechaza un primer nivel que no empieza en 0', () => {
    expect(errores({ ...ok, bajo: [5, 40] })).toContain('El primer nivel debe empezar en 0.')
  })

  it('rechaza rangos invertidos y huecos entre niveles', () => {
    expect(errores({ ...ok, medio: [40, 30] }).join(' ')).toMatch(/Rango inválido en Medio/)
    expect(errores({ ...ok, alto: [75, 90] }).length).toBeGreaterThan(0)
  })
})
