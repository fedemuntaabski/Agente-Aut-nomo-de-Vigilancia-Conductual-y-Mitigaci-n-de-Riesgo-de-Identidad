import { describe, expect, it } from 'vitest'
import { SCORE_DELTA_MIN } from './demoNotifications'
import {
  cuerpoEvento,
  diffUsuarios,
  esAccionFuerte,
  labelNivel,
  snapshotDe,
  textoScore,
  tituloEvento,
  type DemoEvent,
} from './riskDiff'
import type { UsuarioResumen } from '../types'

const ORDEN = ['bajo', 'medio', 'alto', 'critico']

function u(uid: string, nivel: string | null, score: number | null, accion: string | null = 'alertar'): UsuarioResumen {
  return {
    uid,
    risk_score_hibrido: score,
    nivel_sugerido: nivel,
    cobertura: 'completa',
    accion_sugerida: accion,
    ultima_actividad: null,
    en_aprendizaje: false,
    total_events: 100,
    umbral_aprendizaje: 20,
  }
}

const base = (...items: UsuarioResumen[]) => snapshotDe(items)
// Siembra con un uid ajeno para que prev no este vacio.
const semilla = () => base(u('otro', 'bajo', 1))

describe('diffUsuarios', () => {
  it('prev vacio: solo siembra, nunca avisa', () => {
    expect(diffUsuarios(new Map(), [u('a', 'critico', 99)], ORDEN)).toEqual([])
  })

  it('uid nuevo: avisa solo si no esta en el primer nivel', () => {
    expect(diffUsuarios(semilla(), [u('a', 'bajo', 10)], ORDEN)).toEqual([])
    expect(diffUsuarios(semilla(), [u('a', null, null)], ORDEN)).toEqual([])
    const [e] = diffUsuarios(semilla(), [u('a', 'medio', 50)], ORDEN)
    expect(e).toMatchObject({ uid: 'a', motivo: 'nuevo', nivel: 'medio', nivelPrevio: null })
  })

  it('cambio de nivel avisa siempre, tambien la baja al primer nivel', () => {
    const prev = base(u('a', 'medio', 50), u('b', 'alto', 80))
    const eventos = diffUsuarios(prev, [u('a', 'alto', 75), u('b', 'bajo', 10)], ORDEN)
    expect(eventos.map((e) => [e.uid, e.motivo, e.nivelPrevio, e.nivel])).toEqual([
      ['a', 'nivel', 'medio', 'alto'],
      ['b', 'nivel', 'alto', 'bajo'],
    ])
  })

  it('mismo nivel: avisa por delta de score >= SCORE_DELTA_MIN fuera del primer nivel', () => {
    const prev = base(u('a', 'medio', 50), u('b', 'medio', 50), u('c', 'bajo', 10), u('d', 'medio', null))
    const eventos = diffUsuarios(
      prev,
      [
        u('a', 'medio', 50 + SCORE_DELTA_MIN), // borde: avisa
        u('b', 'medio', 50 + SCORE_DELTA_MIN - 0.1), // no llega
        u('c', 'bajo', 10 + 3 * SCORE_DELTA_MIN), // primer nivel: ruido
        u('d', 'medio', 60), // score previo null
      ],
      ORDEN,
    )
    expect(eventos.map((e) => [e.uid, e.motivo])).toEqual([['a', 'score']])
  })

  it('criterio posicional con 6 niveles de nombre custom', () => {
    const orden = ['n1', 'n2', 'n3', 'n4', 'n5', 'n6']
    expect(diffUsuarios(semilla(), [u('a', 'n1', 5)], orden)).toEqual([])
    expect(diffUsuarios(semilla(), [u('a', 'n6', 99)], orden)[0].motivo).toBe('nuevo')
    // Con este orden 'bajo' es desconocido (indice -1): no relevante.
    expect(diffUsuarios(semilla(), [u('a', 'bajo', 99)], orden)).toEqual([])
  })

  it('ordena enforcement primero y despues por severidad', () => {
    const eventos = diffUsuarios(
      semilla(),
      [u('m', 'medio', 40), u('c', 'critico', 95), u('e', 'medio', 45, 'terminar_procesos'), u('a', 'alto', 75)],
      ORDEN,
    )
    expect(eventos.map((e) => e.uid)).toEqual(['e', 'c', 'a', 'm'])
    expect(eventos[0].enforcement).toBe(true)
  })
})

describe('helpers', () => {
  it('snapshotDe guarda nivel, score y accion por uid', () => {
    expect(snapshotDe([u('a', 'alto', 70, 'x')]).get('a')).toEqual({ nivel: 'alto', score: 70, accion: 'x' })
  })

  it('esAccionFuerte', () => {
    expect(esAccionFuerte('terminar_y_denegar')).toBe(true)
    expect(esAccionFuerte('alertar')).toBe(false)
    expect(esAccionFuerte(null)).toBe(false)
  })

  it('textos del aviso', () => {
    const ev = (p: Partial<DemoEvent>): DemoEvent => ({
      uid: 'u1',
      nivel: 'alto',
      nivelPrevio: 'medio',
      score: 72.345,
      accion: 'alertar',
      motivo: 'nivel',
      enforcement: false,
      ts: 0,
      ...p,
    })
    expect(textoScore(null)).toBe('sin score')
    expect(labelNivel('alto')).toBe('Alto')
    expect(tituloEvento(ev({ enforcement: true, accion: 'terminar_procesos' }))).toBe(
      '⚠ Acción de enforcement: terminar_procesos sobre u1',
    )
    expect(tituloEvento(ev({}))).toBe('u1 → Alto')
    expect(tituloEvento(ev({ motivo: 'nuevo' }))).toBe('u1 · nuevo en Alto')
    expect(tituloEvento(ev({ motivo: 'score' }))).toBe('u1 · Alto')
    expect(cuerpoEvento(ev({}))).toBe('Medio → Alto · score 72.3 · acción alertar')
    expect(cuerpoEvento(ev({ motivo: 'score', accion: null, score: null }))).toBe('Nivel Alto · sin score')
  })
})
