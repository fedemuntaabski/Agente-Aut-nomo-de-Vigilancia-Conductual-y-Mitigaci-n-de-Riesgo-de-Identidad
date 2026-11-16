import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import ThresholdsForm from './ThresholdsForm'

const INICIAL: Record<string, [number, number]> = { bajo: [0, 40], medio: [40, 70], alto: [70, 90], critico: [90, 100.0001] }

function montar(initial = INICIAL) {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const qc = new QueryClient({ defaultOptions: { queries: { enabled: false } } })
  render(
    <QueryClientProvider client={qc}>
      <ThresholdsForm initial={initial} onSave={onSave} />
    </QueryClientProvider>,
  )
  return onSave
}

// Inputs numericos en orden: bajo.desde (deshabilitado), bajo.hasta, medio.desde, medio.hasta, alto.desde, alto.hasta, critico.desde.
function cambiar(i: number, valor: string) {
  const input = screen.getAllByRole('spinbutton')[i]
  fireEvent.change(input, { target: { value: valor } })
  fireEvent.blur(input)
}

describe('ThresholdsForm', () => {
  it('rechaza un "desde" por debajo del nivel anterior y no lo aplica', () => {
    montar()
    cambiar(4, '30') // alto desde 30 < medio desde 40
    expect(screen.getByText(/"Alto desde" tiene que ser mayor que 40/)).toBeInTheDocument()
    expect(screen.getAllByRole('spinbutton')[4]).toHaveValue(70)
  })

  it('rechaza un valor vacio y uno por encima del techo', () => {
    montar()
    cambiar(5, '')
    expect(screen.getByText(/Ingresá un número en "Alto hasta"/)).toBeInTheDocument()
    cambiar(6, '150')
    expect(screen.getByText(/"Crítico desde" tiene que ser mayor que 70 y menor que 100.0001/)).toBeInTheDocument()
  })

  it('un cambio valido mueve el limite contiguo y guarda la config', async () => {
    const onSave = montar()
    cambiar(4, '75')
    expect(screen.getAllByRole('spinbutton')[3]).toHaveValue(75) // medio hasta sigue a alto desde
    fireEvent.click(screen.getByRole('button', { name: 'Guardar umbrales' }))
    expect(await screen.findByText('Umbrales guardados.')).toBeInTheDocument()
    expect(onSave).toHaveBeenCalledWith({ ...INICIAL, medio: [40, 75], alto: [75, 90] })
  })

  it('no llama a onSave si la config no pasa las reglas', () => {
    const onSave = montar({ ...INICIAL, bajo: [5, 40] })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar umbrales' }))
    expect(screen.getByText('El primer nivel debe empezar en 0.')).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
  })

  it('muestra el error de la API si el guardado falla', async () => {
    const onSave = montar()
    onSave.mockRejectedValueOnce(new Error('403 sin permiso'))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar umbrales' }))
    expect(await screen.findByText('403 sin permiso')).toBeInTheDocument()
  })
})
