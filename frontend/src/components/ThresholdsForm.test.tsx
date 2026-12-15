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
    expect(screen.getByText(/"Crítico desde" tiene que ser mayor que 70 y como máximo 100,/)).toBeInTheDocument()
    expect(screen.queryByText(/100\.0001/)).not.toBeInTheDocument()
  })

  it('un "hasta" valido mueve el "desde" del nivel de arriba', () => {
    montar()
    cambiar(3, '65') // medio hasta 65 -> alto desde 65
    expect(screen.getAllByRole('spinbutton')[4]).toHaveValue(65)
  })

  it('rechaza un "hasta" que pisa el techo del nivel de arriba', () => {
    montar()
    cambiar(3, '95') // medio hasta 95 >= alto hasta 90
    expect(screen.getByText(/"Medio hasta" tiene que ser mayor que 40 y menor que 90/)).toBeInTheDocument()
    expect(screen.getAllByRole('spinbutton')[3]).toHaveValue(70)
  })

  it('Enter aplica el valor y Escape lo descarta', () => {
    montar()
    const input = () => screen.getAllByRole('spinbutton')[4]
    fireEvent.change(input(), { target: { value: '72' } })
    fireEvent.keyDown(input(), { key: 'Enter' })
    expect(screen.getAllByRole('spinbutton')[3]).toHaveValue(72)
    fireEvent.change(input(), { target: { value: '80' } })
    fireEvent.keyDown(input(), { key: 'Escape' })
    expect(input()).toHaveValue(72)
  })

  it('el ultimo nivel muestra 100 fijo y el primero no se edita', () => {
    montar()
    expect(screen.getByDisplayValue('100')).toBeDisabled()
    expect(screen.getAllByRole('spinbutton')[0]).toBeDisabled()
  })

  it('en solo lectura deshabilita los campos y el boton', () => {
    const onSave = vi.fn()
    const qc = new QueryClient({ defaultOptions: { queries: { enabled: false } } })
    render(
      <QueryClientProvider client={qc}>
        <ThresholdsForm initial={INICIAL} onSave={onSave} readOnly />
      </QueryClientProvider>,
    )
    for (const input of screen.getAllByRole('spinbutton')) expect(input).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Guardar umbrales' })).toBeDisabled()
  })

  it('muestra "Guardando..." mientras espera la respuesta', async () => {
    const onSave = montar()
    let liberar: () => void = () => {}
    onSave.mockReturnValueOnce(new Promise<void>((r) => { liberar = r }))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar umbrales' }))
    expect(await screen.findByRole('button', { name: 'Guardando...' })).toBeDisabled()
    liberar()
    expect(await screen.findByText('Umbrales guardados.')).toBeInTheDocument()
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
