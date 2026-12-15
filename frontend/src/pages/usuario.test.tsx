import { afterEach, describe, expect, it, vi } from 'vitest'
import { cloneElement } from 'react'
import type { ReactElement } from 'react'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import UserDetailPage from './UserDetailPage'
import UserExplanationPage from './UserExplanationPage'
import { llamadas, mockApi, renderPagina, RespuestaHttp } from '../test/api'
import { UMBRALES } from '../test/fixtures/datos'
import scoreBase from '../test/fixtures/score.json'
import { setDashboardRole } from '../lib/dashboardAuth'
import type { EventoRecienteItem, EventoScoreOut } from '../types'

// jsdom no mide el layout: ResponsiveContainer quedaria en 0x0 y los graficos sin puntos.
vi.mock('recharts', async (importOriginal) => {
  const mod = await importOriginal<typeof import('recharts')>()
  return {
    ...mod,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      cloneElement(children as ReactElement<{ width: number; height: number }>, { width: 800, height: 300 }),
  }
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const UID = 'structural-teal-starfish-homeeconomist'
const BASE = `/usuarios/${UID}`

const SCORE: EventoScoreOut = {
  ...(scoreBase as EventoScoreOut),
  risk_score_hibrido: 50,
  nivel_sugerido: 'alto',
  cobertura: 'completa',
  accion_id: 'denegar_carpeta',
  accion_sugerida: 'Bloquear la carpeta protegida.',
  regla_piso_aplicada: true,
  en_aprendizaje: true,
  total_events: 12,
  explicacion: [
    { feature: 'n_file_events', z_score: 4.2, direccion: 'por_encima' },
    { feature: 'off_hours_ratio', z_score: 2.5, direccion: 'por_encima' },
    { feature: 'feature_nueva', z_score: -1.2, direccion: 'por_debajo' },
  ],
  role: 'analista',
  department: 'finanzas',
  iam_nivel: 'alto',
  iam_sesiones_revocadas: true,
  last_confirmacion_accion_id: 'denegar_carpeta',
  last_confirmacion_estado: 'ok',
  last_confirmacion_timestamp: '2017-12-11T10:00:00+00:00',
  last_confirmacion_detalle: ['icacls C:\\demo /deny usuario:(OI)(CI)F'],
}

// Mas reciente primero, como lo devuelve la API.
const EVENTOS: EventoRecienteItem[] = [
  { timestamp: '2017-12-11T10:05:00+00:00', tipo: 'file_written', risk_score_hibrido: 50, nivel_sugerido: 'alto', accion_id: 'denegar_carpeta', detalle: 'C:/demo/informe.xlsx', explicacion: [{ feature: 'n_file_events', z_score: 4.2, direccion: 'por_encima' }] },
  { timestamp: '2017-12-11T10:00:00+00:00', tipo: 'file_deleted', risk_score_hibrido: 82, nivel_sugerido: 'alto', accion_id: 'terminar_procesos' },
  { timestamp: '2017-12-11T09:55:00+00:00', tipo: 'evento_raro', risk_score_hibrido: null, nivel_sugerido: null, accion_id: null },
  { timestamp: '2017-12-11T09:50:00+00:00', tipo: 'login_successful', risk_score_hibrido: 30, nivel_sugerido: 'bajo', accion_id: 'alertar' },
]

const HISTORIAL = {
  uid: UID,
  items: [
    { fecha: '2017-12-10', risk_score_hibrido: 40.5, nivel_sugerido: 'medio', cobertura: 'completa', accion_sugerida: 'x' },
    { fecha: '2017-12-09', risk_score_hibrido: null, nivel_sugerido: null, cobertura: 'sin_score', accion_sugerida: 'x' },
    { fecha: '2017-12-08', risk_score_hibrido: 20, nivel_sugerido: 'bajo', cobertura: 'completa', accion_sugerida: 'x' },
  ],
}

function apiUsuario(extra: Record<string, unknown> = {}) {
  return mockApi({
    [`GET ${BASE}/score`]: SCORE,
    [`GET ${BASE}/historial`]: HISTORIAL,
    [`GET ${BASE}/eventos-recientes`]: { uid: UID, items: EVENTOS },
    'GET /config/umbrales': UMBRALES,
    ...extra,
  })
}

const detalle = () => renderPagina(<UserDetailPage />, { ruta: BASE, patron: '/usuarios/:uid' })
const explicacion = () => renderPagina(<UserExplanationPage />, { ruta: `${BASE}/explicacion`, patron: '/usuarios/:uid/explicacion' })

describe('UserDetailPage', () => {
  it('muestra el score, el IAM, la ultima confirmacion, el historico y los eventos recientes', async () => {
    apiUsuario()
    detalle()

    expect(await screen.findByText('Detalle de usuario')).toBeInTheDocument()
    expect(screen.getByText('analista · finanzas')).toBeInTheDocument()
    expect(screen.getByText(/IAM: Alto · sesiones cerradas/)).toBeInTheDocument()
    expect(screen.getAllByText('50.0')[0]).toHaveClass('text-4xl')
    expect(screen.getByText(/Eventos de archivos por encima de lo habitual/)).toBeInTheDocument()
    expect(screen.getByText(/Última acción confirmada: denegar_carpeta — ok/)).toBeInTheDocument()
    expect(screen.getByText(/icacls/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Por qué este nivel/ })).toHaveAttribute('href', `${BASE}/explicacion`)

    expect(await screen.findByText(/El punto de hoy es provisional/)).toBeInTheDocument()
    expect(await screen.findByText('modificó un archivo')).toBeInTheDocument()
    expect(screen.getByText('evento_raro')).toBeInTheDocument()
    expect(screen.getByText('C:/demo/informe.xlsx')).toBeInTheDocument()
    expect(screen.getByText('Trabajó con más archivos de lo habitual')).toBeInTheDocument()
    expect(screen.getByText('Terminar procesos')).toBeInTheDocument()
  })

  it('con un solo dia cerrado lo resume en texto y sin eventos lo indica', async () => {
    apiUsuario({
      [`GET ${BASE}/historial`]: { uid: UID, items: [HISTORIAL.items[0]] },
      [`GET ${BASE}/eventos-recientes`]: { uid: UID, items: [] },
    })
    detalle()
    expect(await screen.findByText(/Un solo día cerrado hasta ahora \(10\/12\/2017\): score 40.5/)).toBeInTheDocument()
    expect(await screen.findByText('Sin eventos registrados.')).toBeInTheDocument()
  })

  it('muestra los errores del historico y de los eventos recientes sin tapar el score', async () => {
    apiUsuario({
      [`GET ${BASE}/historial`]: new RespuestaHttp(500, { detail: 'historial caido' }),
      [`GET ${BASE}/eventos-recientes`]: new RespuestaHttp(500, { detail: 'eventos caidos' }),
    })
    detalle()
    expect(await screen.findByText('historial caido')).toBeInTheDocument()
    expect(await screen.findByText('eventos caidos')).toBeInTheDocument()
    expect(screen.getByText('Detalle de usuario')).toBeInTheDocument()
  })

  it('un usuario inexistente muestra el 404 de la API', async () => {
    apiUsuario({ [`GET ${BASE}/score`]: new RespuestaHttp(404, { detail: 'Usuario sin estado' }) })
    detalle()
    expect(await screen.findByText('Usuario sin estado')).toBeInTheDocument()
  })

  it('borrar usuario pide confirmacion, llama a DELETE y vuelve al listado', async () => {
    const fetch = apiUsuario({ [`DELETE ${BASE}`]: new RespuestaHttp(204) })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    detalle()
    const boton = await screen.findByRole('button', { name: 'Borrar usuario (demo)' })

    await userEvent.click(boton)
    expect(llamadas(fetch, `DELETE ${BASE}`)).toHaveLength(0)

    await userEvent.click(boton)
    expect(confirm).toHaveBeenCalledTimes(2)
    expect(await screen.findByTestId('ubicacion')).toHaveTextContent(/^\/$/)
    expect(llamadas(fetch, `DELETE ${BASE}`)).toHaveLength(1)
  })

  it('si el borrado falla muestra el error', async () => {
    apiUsuario({ [`DELETE ${BASE}`]: new RespuestaHttp(403, { detail: 'Requiere admin' }) })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    detalle()
    await userEvent.click(await screen.findByRole('button', { name: 'Borrar usuario (demo)' }))
    expect(await screen.findByText('Requiere admin')).toBeInTheDocument()
  })

  it('con rol operador el boton de borrado queda deshabilitado', async () => {
    setDashboardRole('operador')
    apiUsuario()
    detalle()
    expect(await screen.findByRole('button', { name: 'Borrar usuario (demo)' })).toBeDisabled()
  })
})

describe('UserExplanationPage', () => {
  it('explica el nivel, el desfase de franja, la regla de piso, las señales y la accion', async () => {
    apiUsuario()
    const { container } = explicacion()

    expect(await screen.findByText('Por qué pasó esto')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText(/y ese nivel empieza en/)).toBeInTheDocument())
    expect(screen.getByText(/cae en la franja/)).toHaveTextContent('Medio')
    expect(screen.getByText(/nunca deja el nivel por debajo/)).toBeInTheDocument()
    expect(screen.getByText(/Lo que más pesó/)).toHaveTextContent(
      'trabajó con más archivos de lo habitual (muy fuera de lo típico); tuvo más actividad fuera de horario de lo habitual (bastante fuera de lo típico) y feature_nueva por debajo de lo habitual (algo fuera de lo típico)',
    )
    expect(screen.getByText(/Todavía está aprendiendo/)).toHaveTextContent('12 de 20 eventos')
    expect(screen.getAllByText('bloquear el acceso a la carpeta protegida')).toHaveLength(2)
    expect(screen.getByText(/Último resultado informado por el agente/)).toHaveTextContent('denegar_carpeta — ok')
    expect(screen.getByText('Muy fuera de lo típico')).toBeInTheDocument()

    // Evolucion: de Bajo (30) a Alto (50), con la mayor suba en el borrado y el pico en 82.
    const lectura = await screen.findByText(/Al principio de este tramo/)
    expect(lectura).toHaveTextContent('Bajo (30.0)')
    expect(lectura).toHaveTextContent('La mayor suba fue de 52.0 puntos cuando el usuario borró un archivo')
    expect(lectura).toHaveTextContent('El punto más alto fue Alto (82.0)')
    expect(screen.getByText(/Últimos 4 eventos evaluados/)).toBeInTheDocument()
    // Puntos del grafico: rombo para acciones distintas de alertar, circulo para alertar.
    await waitFor(() => expect(container.querySelectorAll('polygon').length).toBeGreaterThan(2))
    expect(container.querySelector('circle[r="4"]')).not.toBeNull()
  })

  it('explica un critico por la regla de ubicacion y separa la novedad de las señales del modelo', async () => {
    apiUsuario({
      [`GET ${BASE}/score`]: {
        ...SCORE,
        risk_score_hibrido: 86.8,
        nivel_sugerido: 'critico',
        cobertura: 'parcial',
        regla_piso_aplicada: false,
        motivo: 'Score ISO calibrado. Nivel minimo critico por ubicacion nueva (RU), regla de ubicacion.',
        explicacion: [
          { feature: 'n_file_events', z_score: 3.1, direccion: 'por_encima' },
          { feature: 'primer acceso a carpeta:Sueldos 2026', z_score: 1, direccion: 'por_encima' },
          { feature: 'primer acceso a destino:203.0.113.7 (informativo)', z_score: 1, direccion: 'por_encima' },
        ],
      },
    })
    explicacion()
    expect(await screen.findByText(/La regla de ubicación fijó el nivel mínimo en Crítico/)).toHaveTextContent(
      '(RU). El modelo no usa el país',
    )
    expect(screen.getByText(/por una regla de nivel o con la/)).toBeInTheDocument()
    expect(screen.queryByText(/nunca deja el nivel por debajo/)).not.toBeInTheDocument()
    expect(screen.getByText(/Lo que más pesó/)).toHaveTextContent('trabajó con más archivos de lo habitual (muy fuera de lo típico).')
    expect(screen.getByText(/Como contexto/)).toHaveTextContent(
      'usó por primera vez la carpeta Sueldos 2026; usó por primera vez el destino de red 203.0.113.7.',
    )
    expect(screen.getByText('Usó por primera vez la carpeta Sueldos 2026')).toBeInTheDocument()
    expect(screen.getByText(/no suma al puntaje/)).toBeInTheDocument()
    expect(screen.getAllByText(/fuera de lo típico$/)).toHaveLength(1)
    expect(screen.getByText('El score usa el modelo de comportamiento del día (Isolation Forest).')).toBeInTheDocument()
  })

  it('sin score ni eventos lo dice en lenguaje llano', async () => {
    apiUsuario({
      [`GET ${BASE}/score`]: {
        ...SCORE,
        risk_score_hibrido: null,
        nivel_sugerido: null,
        cobertura: 'sin_score',
        explicacion: null,
        accion_id: null,
        accion_sugerida: 'alertar',
        last_confirmacion_accion_id: null,
      },
      [`GET ${BASE}/eventos-recientes`]: { uid: UID, items: [] },
    })
    explicacion()
    expect(await screen.findByText('Todavía no hay datos suficientes para calcular un riesgo.')).toBeInTheDocument()
    expect(await screen.findByText('Sin eventos registrados.')).toBeInTheDocument()
    expect(screen.getByText(/Ningún indicador se desvió/)).toBeInTheDocument()
    expect(screen.getByText('Todavía no hay score para este usuario.')).toBeInTheDocument()
    expect(screen.getByText('solo generar una alerta')).toBeInTheDocument()
  })

  it('muestra el error de eventos y el del score', async () => {
    apiUsuario({ [`GET ${BASE}/eventos-recientes`]: new RespuestaHttp(500, { detail: 'eventos caidos' }) })
    explicacion()
    expect(await screen.findByText('eventos caidos')).toBeInTheDocument()
  })

  it('si el score falla muestra el error de la API', async () => {
    apiUsuario({ [`GET ${BASE}/score`]: new RespuestaHttp(500, { detail: 'score caido' }) })
    explicacion()
    expect(await screen.findByText('score caido')).toBeInTheDocument()
  })
})
