import { describe, expect, it } from 'vitest'
import {
  nivelAccentClassName,
  nivelIndex,
  nivelLabel,
  nivelPeso,
  nivelRowAccentClassName,
  nivelStyle,
  nivelTextClassName,
} from './nivelDisplay'

// Nombres arbitrarios (RF-13): el color sale de la posicion, no del nombre.
const ORDENES: Record<number, string[]> = {
  3: ['verde', 'amarillo', 'rojo'],
  4: ['bajo', 'medio', 'alto', 'critico'],
  5: ['n1', 'n2', 'n3', 'n4', 'n5'],
  6: ['n1', 'n2', 'n3', 'n4', 'n5', 'n6'],
}
const PALETA = ['risk-low', 'risk-medium', 'risk-high', 'risk-critical', 'risk-fifth', 'risk-sixth']

describe.each([3, 4, 5, 6])('con %i niveles', (n) => {
  const orden = ORDENES[n]

  it('color e icono por posicion ordinal', () => {
    orden.forEach((nivel, i) => {
      const s = nivelStyle(nivel, orden)
      expect(s.className).toContain(`bg-${PALETA[i]}-bg`)
      expect(s.Icon).not.toBeNull()
      expect(nivelAccentClassName(nivel, orden)).toBe(`border-l-2 border-l-${PALETA[i]}-text`)
      expect(nivelTextClassName(nivel, orden)).toBe(`text-${PALETA[i]}-text`)
    })
    const iconos = new Set(orden.map((nivel) => nivelStyle(nivel, orden).Icon))
    expect(iconos.size).toBe(n)
  })

  it('acento de fila solo en los 2 niveles mas severos', () => {
    orden.forEach((nivel, i) => {
      const acento = nivelRowAccentClassName(nivel, orden)
      if (i >= n - 2) expect(acento).toBe(nivelAccentClassName(nivel, orden))
      else expect(acento).toBe('border-l-2 border-l-transparent')
    })
  })

  it('peso: el mas severo primero, desconocido y null al final', () => {
    expect(orden.map((nivel) => nivelPeso(nivel, orden))).toEqual([...Array(n).keys()].reverse())
    expect(nivelPeso(null, orden)).toBe(n)
    expect(nivelPeso('otro', orden)).toBe(n)
  })
})

describe('casos fuera de la paleta', () => {
  it('null y nivel desconocido usan el estilo neutro', () => {
    const orden = ORDENES[4]
    for (const nivel of [null, 'otro']) {
      expect(nivelStyle(nivel, orden).Icon).toBeNull()
      expect(nivelAccentClassName(nivel, orden)).toBe('border-l-2 border-l-transparent')
      expect(nivelTextClassName(nivel, orden)).toBe('text-text')
      expect(nivelRowAccentClassName(nivel, orden)).toBe('border-l-2 border-l-transparent')
    }
    expect(nivelIndex(null, orden)).toBe(-1)
  })

  it('un septimo nivel no tiene color propio', () => {
    const orden = ['a', 'b', 'c', 'd', 'e', 'f', 'g']
    expect(nivelStyle('g', orden).Icon).toBeNull()
    expect(nivelAccentClassName('g', orden)).toBe('border-l-2 border-l-transparent')
    expect(nivelTextClassName('g', orden)).toBe('text-text')
  })
})

describe('nivelLabel', () => {
  it('overrides de los 4 default, capitaliza el resto, null = Sin datos', () => {
    expect(nivelLabel('critico')).toBe('Crítico')
    expect(nivelLabel('bajo')).toBe('Bajo')
    expect(nivelLabel('extremo')).toBe('Extremo')
    expect(nivelLabel(null)).toBe('Sin datos')
  })
})
