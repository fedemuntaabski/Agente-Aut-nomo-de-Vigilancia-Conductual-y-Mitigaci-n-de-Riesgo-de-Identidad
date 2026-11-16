import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import RiskBadge from './RiskBadge'
import CoverageBadge from './CoverageBadge'
import LearningProgressBadge from './LearningProgressBadge'
import { formatScore, franjaDeScore, nivelLabel, nivelPeso, nivelStyle } from '../lib/nivelDisplay'

// Sin datos de umbrales, useNivelOrden usa los 4 niveles por defecto (query deshabilitada: no hay fetch).
function conQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

describe('RiskBadge', () => {
  it.each([
    ['bajo', 'Bajo', 'bg-risk-low-bg'],
    ['medio', 'Medio', 'bg-risk-medium-bg'],
    ['alto', 'Alto', 'bg-risk-high-bg'],
    ['critico', 'Crítico', 'bg-risk-critical-bg'],
  ])('%s muestra "%s" con la clase %s', (nivel, texto, clase) => {
    conQuery(<RiskBadge nivel={nivel} />)
    expect(screen.getByText(texto)).toHaveClass(clase)
  })

  it('sin nivel muestra "Sin datos" con el estilo neutro', () => {
    conQuery(<RiskBadge nivel={null} />)
    expect(screen.getByText('Sin datos')).toHaveClass('text-text-muted')
  })
})

describe('CoverageBadge', () => {
  it.each([
    ['completa', 'Completa', 'bg-coverage-full-bg'],
    ['parcial', 'Parcial', 'bg-coverage-partial-bg'],
    ['sin_score', 'Sin score', 'bg-coverage-none-bg'],
  ] as const)('%s muestra "%s"', (cobertura, texto, clase) => {
    render(<CoverageBadge cobertura={cobertura} />)
    expect(screen.getByText(texto)).toHaveClass(clase)
  })
})

describe('LearningProgressBadge', () => {
  it('no se muestra fuera del aprendizaje', () => {
    const { container } = render(<LearningProgressBadge enAprendizaje={false} totalEvents={5} umbral={10} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('muestra el progreso y lo topea en 100 %', () => {
    const { container } = render(<LearningProgressBadge enAprendizaje totalEvents={30} umbral={20} />)
    expect(screen.getByText(/En aprendizaje \(30\/20\)/)).toBeInTheDocument()
    expect(container.querySelector('[style]')).toHaveStyle({ width: '100%' })
  })
})

describe('nivelDisplay', () => {
  const orden = ['bajo', 'medio', 'alto', 'critico']

  it('nombres arbitrarios: label capitalizado, estilo por posicion y fallback fuera de rango', () => {
    expect(nivelLabel('extremo')).toBe('Extremo')
    expect(nivelStyle('critico', orden).className).toContain('risk-critical')
    expect(nivelStyle('otro', orden).Icon).toBeNull()
  })

  it('peso de orden, franja de un score y formato', () => {
    expect(orden.map((n) => nivelPeso(n, orden))).toEqual([3, 2, 1, 0])
    expect(nivelPeso(null, orden)).toBe(4)
    expect(franjaDeScore(75, { bajo: [0, 40], medio: [40, 70], alto: [70, 90] })).toBe('alto')
    expect(franjaDeScore(null, { bajo: [0, 40] })).toBeUndefined()
    expect(formatScore(64.835)).toBe('64.8')
  })
})
