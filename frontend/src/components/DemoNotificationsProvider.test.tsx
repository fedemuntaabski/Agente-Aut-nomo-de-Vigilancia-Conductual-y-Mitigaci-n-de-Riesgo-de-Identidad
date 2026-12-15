import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Toaster } from 'sonner'
import DemoNotificationsProvider from './DemoNotificationsProvider'
import RecentActivityPanel from './RecentActivityPanel'
import { useRowPulse } from '../hooks/useDemoEvents'
import { PULSE_MS } from '../lib/demoNotifications'
import { UMBRALES, usuario } from '../test/fixtures/datos'
import type { UsuarioResumen } from '../types'

afterEach(() => {
  vi.unstubAllGlobals()
})

const UIDS = ['u-medio', 'u-alto', 'u-critico', 'u-fuerte', 'u-sin-nivel', 'u-nuevo']

function Filas() {
  const pulso = useRowPulse()
  return (
    <ul>
      {UIDS.map((uid) => (
        <li key={uid} data-testid={uid} className={pulso(uid, uid === 'u-sin-nivel' ? null : uid.replace('u-', '').replace('fuerte', 'critico'))} />
      ))}
    </ul>
  )
}

function montar() {
  const qc = new QueryClient({ defaultOptions: { queries: { enabled: false } } })
  qc.setQueryData(['umbrales'], UMBRALES)
  render(
    <QueryClientProvider client={qc}>
      <DemoNotificationsProvider>
        <RecentActivityPanel />
        <Filas />
      </DemoNotificationsProvider>
      <Toaster />
    </QueryClientProvider>,
  )
  const publicar = (items: UsuarioResumen[]) =>
    act(() => {
      qc.setQueryData(['usuarios', { limit: 100, offset: 0 }], { items, total: items.length, limit: 100, offset: 0 })
    })
  return { qc, publicar }
}

const INICIAL = [
  usuario({ uid: 'u-medio', nivel_sugerido: 'bajo', risk_score_hibrido: 30 }),
  usuario({ uid: 'u-alto', nivel_sugerido: 'medio', risk_score_hibrido: 60 }),
  usuario({ uid: 'u-critico', nivel_sugerido: 'alto', risk_score_hibrido: 80 }),
  usuario({ uid: 'u-fuerte', nivel_sugerido: 'alto', risk_score_hibrido: 85 }),
  usuario({ uid: 'u-sin-nivel', nivel_sugerido: 'medio', risk_score_hibrido: 50 }),
]

const CAMBIOS = [
  usuario({ uid: 'u-medio', nivel_sugerido: 'medio', risk_score_hibrido: 45 }),
  usuario({ uid: 'u-alto', nivel_sugerido: 'alto', risk_score_hibrido: 75 }),
  usuario({ uid: 'u-critico', nivel_sugerido: 'critico', risk_score_hibrido: 93 }),
  usuario({ uid: 'u-fuerte', nivel_sugerido: 'critico', risk_score_hibrido: 97, accion_sugerida: 'terminar_y_denegar' }),
  usuario({ uid: 'u-sin-nivel', nivel_sugerido: null, risk_score_hibrido: null }),
  usuario({ uid: 'u-nuevo', nivel_sugerido: 'alto', risk_score_hibrido: 72 }),
]

describe('DemoNotificationsProvider', () => {
  it('la carga inicial no avisa; los cambios siguientes generan toasts, panel, notificacion y pulso', async () => {
    const notificaciones: string[] = []
    vi.stubGlobal(
      'Notification',
      class {
        static permission = 'granted'
        constructor(titulo: string) {
          notificaciones.push(titulo)
        }
      },
    )
    const { qc, publicar } = montar()

    publicar(INICIAL)
    expect(screen.queryByText(/Actividad reciente/)).toBeNull()

    // Una query ajena a ['usuarios'] no se observa.
    act(() => {
      qc.setQueryData(['health'], { status: 'healthy' })
    })

    publicar(CAMBIOS)
    expect(await screen.findByText(/Actividad reciente/)).toHaveTextContent('(6)')
    expect(await screen.findByText('⚠ Acción de enforcement: terminar_y_denegar sobre u-fuerte')).toBeInTheDocument()
    expect(await screen.findByText('+2 cambios más en este ciclo')).toBeInTheDocument()
    expect(notificaciones).toHaveLength(4)
    expect(notificaciones[0]).toContain('u-fuerte')

    expect(screen.getByTestId('u-medio')).toHaveClass('demo-pulso', 'demo-pulso-medio')
    expect(screen.getByTestId('u-alto')).toHaveClass('demo-pulso-alto')
    expect(screen.getByTestId('u-critico')).toHaveClass('demo-pulso-critico')
    expect(screen.getByTestId('u-sin-nivel')).toHaveClass('demo-pulso')
    expect(screen.getByTestId('u-sin-nivel')).not.toHaveClass('demo-pulso-medio')

    // Un cambio repetido del mismo uid reinicia su pulso; despues de PULSE_MS se apaga.
    publicar([...CAMBIOS.slice(0, 5), usuario({ uid: 'u-nuevo', nivel_sugerido: 'critico', risk_score_hibrido: 99 })])
    expect(await screen.findByText(/Actividad reciente/)).toHaveTextContent('(7)')
    expect(await screen.findByText('u-nuevo → Crítico')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('u-medio').className).toBe(''), { timeout: PULSE_MS + 1500 })
  })
})
