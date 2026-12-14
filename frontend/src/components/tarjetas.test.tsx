import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import ThemeToggle from './ThemeToggle'
import UserScoreCard from './UserScoreCard'

// Sin datos de umbrales, useNivelOrden usa los 4 niveles por defecto (query deshabilitada: no hay fetch).
function conQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

describe('ThemeToggle', () => {
  it('arranca en oscuro, alterna y guarda la eleccion', () => {
    localStorage.removeItem('ueba-theme')
    render(<ThemeToggle />)
    const boton = screen.getByRole('button', { name: 'Cambiar a modo claro' })
    expect(document.documentElement.dataset.theme).toBe('dark')
    fireEvent.click(boton)
    expect(screen.getByRole('button', { name: 'Cambiar a modo oscuro' })).toBeInTheDocument()
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('ueba-theme')).toBe('light')
  })

  it('respeta el modo claro guardado', () => {
    localStorage.setItem('ueba-theme', 'light')
    render(<ThemeToggle />)
    expect(screen.getByRole('button', { name: 'Cambiar a modo oscuro' })).toHaveAttribute('title', 'Modo oscuro')
  })
})

const BASE = {
  uid: 'lucia.fernandez',
  riskScore: 86.8,
  nivel: 'critico',
  cobertura: 'parcial' as const,
  accionSugerida: 'Terminar procesos y denegar carpeta',
  enAprendizaje: false,
  totalEvents: 120,
  umbralAprendizaje: 20,
}

describe('UserScoreCard', () => {
  it('muestra puntaje, motivo, explicacion, IAM y la ultima confirmacion con su detalle', () => {
    conQuery(
      <UserScoreCard
        {...BASE}
        role="analista"
        department="Administración"
        motivo="Nivel minimo critico por ubicacion nueva (RU), regla de ubicacion."
        explicacion={[{ feature: 'n_file_events', z_score: 3.2, direccion: 'por_encima' }]}
        iamNivel="critico"
        iamSesionesRevocadas
        confirmacion={{
          accionId: 'terminar_y_denegar',
          estado: 'ejecutado',
          timestamp: '2026-12-14T16:29:11Z',
          detalle: ['proceso 1234 terminado', 'carpeta denegada'],
        }}
      />,
    )
    expect(screen.getByText('86.8')).toBeInTheDocument()
    expect(screen.getByText('analista · Administración')).toBeInTheDocument()
    expect(screen.getByText(/regla de ubicacion\. Eventos de archivos por encima de lo habitual/)).toBeInTheDocument()
    expect(screen.getByText(/IAM: Crítico · sesiones cerradas/)).toBeInTheDocument()
    expect(screen.getByText(/terminar_y_denegar — ejecutado \(/)).toBeInTheDocument()
    expect(screen.getByText('carpeta denegada')).toBeInTheDocument()
  })

  it('sin puntaje, sin motivo ni confirmacion muestra guiones y oculta lo opcional', () => {
    conQuery(<UserScoreCard {...BASE} riskScore={null} nivel={null} department="Ventas" explicacion={[]} />)
    expect(screen.getAllByText('—')).toHaveLength(1)
    expect(screen.getByText(/Última acción confirmada:/)).toHaveTextContent('Última acción confirmada: —')
    expect(screen.getByText('Ventas')).toBeInTheDocument()
    expect(screen.queryByText(/Por qué:/)).not.toBeInTheDocument()
    expect(screen.queryByText(/IAM:/)).not.toBeInTheDocument()
  })

  it('confirmacion sin estado ni fecha y IAM sin sesiones cerradas', () => {
    conQuery(
      <UserScoreCard {...BASE} motivo="Piso aplicado." iamNivel="alto" confirmacion={{ accionId: 'alertar' }} />,
    )
    expect(screen.getByText(/Última acción confirmada:/)).toHaveTextContent('alertar — —')
    expect(screen.getByText('IAM: Alto')).toBeInTheDocument()
    expect(screen.getByText('Por qué: Piso aplicado.')).toBeInTheDocument()
  })
})
