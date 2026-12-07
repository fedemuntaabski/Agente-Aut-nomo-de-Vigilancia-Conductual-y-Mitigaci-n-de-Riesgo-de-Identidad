import { afterEach, describe, expect, it, vi } from 'vitest'
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import UsersListPage from './UsersListPage'
import AlertsPage from './AlertsPage'
import HistorialUsuariosPage from './HistorialUsuariosPage'
import SystemHealthPage from './SystemHealthPage'
import { mockApi, renderPagina, RespuestaHttp } from '../test/api'
import { UMBRALES, USUARIOS, usuario } from '../test/fixtures/datos'

afterEach(() => {
  vi.unstubAllGlobals()
})

function filas() {
  return screen.getAllByRole('row').slice(1)
}

describe('UsersListPage', () => {
  it('lista los usuarios del mas severo al menos severo con cola, aprendizaje y aviso de franja', async () => {
    mockApi({ 'GET /usuarios': USUARIOS, 'GET /config/umbrales': UMBRALES })
    renderPagina(<UsersListPage />)

    expect(await screen.findByText('5 de 5 usuarios')).toBeInTheDocument()
    expect(filas().map((f) => within(f).getAllByRole('cell')[0].textContent)).toEqual([
      'ana-critico',
      'beto-alto',
      'carla-piso',
      'dani-bajo',
      'eva-nueva',
    ])
    const ana = filas()[0]
    expect(within(ana).getByText('En cola (2 clases)')).toBeInTheDocument()
    expect(within(ana).getByText('Sin reportar hace 15 min')).toBeInTheDocument()
    expect(within(ana).getByText('95.2')).toBeInTheDocument()
    expect(within(ana).getByRole('link', { name: 'ana-critico' })).toHaveAttribute('href', '/usuarios/ana-critico')
    expect(within(filas()[3]).getByText('En aprendizaje (5/20)')).toBeInTheDocument()
    // carla tiene nivel alto pero 50 cae en la franja medio de los umbrales vigentes.
    expect(await within(filas()[2]).findByLabelText(/cae en Medio/)).toBeInTheDocument()
    expect(within(filas()[4]).getAllByText('—').length).toBeGreaterThan(0)
  })

  it('filtra por nivel y muestra la fila vacia cuando no hay coincidencias', async () => {
    mockApi({ 'GET /usuarios': USUARIOS, 'GET /config/umbrales': UMBRALES })
    renderPagina(<UsersListPage />)
    const filtro = await screen.findByRole('combobox')

    await userEvent.selectOptions(filtro, 'alto')
    expect(screen.getByText('2 de 5 usuarios')).toBeInTheDocument()
    expect(filas()).toHaveLength(2)

    await userEvent.selectOptions(filtro, 'medio')
    expect(screen.getByText('No hay usuarios para este filtro.')).toBeInTheDocument()
  })

  it('muestra el error de la API con boton de reintento', async () => {
    const fetch = mockApi({ 'GET /usuarios': new RespuestaHttp(500, { detail: 'Redis no responde' }) })
    renderPagina(<UsersListPage />)
    expect(await screen.findByText('Redis no responde')).toBeInTheDocument()
    const antes = fetch.mock.calls.length
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(fetch.mock.calls.length).toBeGreaterThan(antes)
  })
})

describe('AlertsPage', () => {
  it('muestra solo los dos niveles mas severos y permite reconocer una alerta', async () => {
    mockApi({ 'GET /usuarios': USUARIOS, 'GET /config/umbrales': UMBRALES })
    renderPagina(<AlertsPage />)

    expect(await screen.findByText('(3)')).toBeInTheDocument()
    expect(screen.getByText(/Alto o Crítico/)).toBeInTheDocument()
    expect(filas()[0]).toHaveTextContent('ana-critico')
    expect(screen.queryByText('dani-bajo')).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Reconocer alerta de ana-critico' }))
    expect(within(filas()[0]).getByText('Reconocida')).toBeInTheDocument()
    expect(JSON.parse(sessionStorage.getItem('ueba-alert-ack') ?? '[]')).toEqual(['ana-critico'])
    expect(screen.getAllByRole('button', { name: /Reconocer alerta/ })).toHaveLength(2)
  })

  it('sin usuarios en niveles severos muestra "Sin alertas activas."', async () => {
    mockApi({ 'GET /usuarios': { ...USUARIOS, items: [usuario({ uid: 'solo-bajo' })], total: 1 } })
    renderPagina(<AlertsPage />)
    expect(await screen.findByText('Sin alertas activas.')).toBeInTheDocument()
  })

  it('muestra el error de la API', async () => {
    mockApi({ 'GET /usuarios': new RespuestaHttp(503, { detail: 'API caida' }) })
    renderPagina(<AlertsPage />)
    expect(await screen.findByText('API caida')).toBeInTheDocument()
  })
})

describe('HistorialUsuariosPage', () => {
  it('lista los usuarios con historial como links al detalle', async () => {
    mockApi({ 'GET /usuarios/historial': { items: [{ uid: 'ana-critico' }, { uid: 'beto alto' }], total: 2, postgres_ok: true } })
    renderPagina(<HistorialUsuariosPage />)
    expect(await screen.findByRole('link', { name: 'beto alto' })).toHaveAttribute('href', '/usuarios/beto%20alto')
    expect(screen.getByText('(2)')).toBeInTheDocument()
  })

  it('sin Postgres avisa que el historial no esta disponible', async () => {
    mockApi({ 'GET /usuarios/historial': { items: [], total: 0, postgres_ok: false } })
    renderPagina(<HistorialUsuariosPage />)
    expect(await screen.findByText(/El historial no está disponible/)).toBeInTheDocument()
  })

  it('sin usuarios con historial lo dice', async () => {
    mockApi({ 'GET /usuarios/historial': { items: [], total: 0, postgres_ok: true } })
    renderPagina(<HistorialUsuariosPage />)
    expect(await screen.findByText('No hay usuarios con historial.')).toBeInTheDocument()
  })

  it('muestra el error de la API', async () => {
    mockApi({ 'GET /usuarios/historial': new RespuestaHttp(500, { detail: 'fallo historial' }) })
    renderPagina(<HistorialUsuariosPage />)
    expect(await screen.findByText('fallo historial')).toBeInTheDocument()
  })
})

describe('SystemHealthPage', () => {
  it('muestra el estado saludable, Redis en modo de prueba y Postgres sin configurar', async () => {
    mockApi({
      'GET /health': {
        status: 'healthy',
        artefactos_cargados: true,
        redis_ok: true,
        redis_modo: 'fake',
        postgres_configurado: false,
        detalle: { isoforest: true, novedad: false },
      },
    })
    renderPagina(<SystemHealthPage />)
    expect(await screen.findByText('Saludable')).toBeInTheDocument()
    expect(screen.getByText('OK (modo de prueba)')).toBeInTheDocument()
    expect(screen.getByText('No configurado')).toBeInTheDocument()
    expect(screen.getByText('FALLA')).toBeInTheDocument()
  })

  it('con el sistema degradado lo marca y muestra Postgres caido', async () => {
    mockApi({
      'GET /health': {
        status: 'degraded',
        artefactos_cargados: false,
        redis_ok: false,
        redis_modo: 'real',
        postgres_configurado: true,
        postgres_ok: false,
        detalle: {},
      },
    })
    renderPagina(<SystemHealthPage />)
    expect(await screen.findByText('Degradado')).toBeInTheDocument()
    expect(screen.getAllByText('Caído')).toHaveLength(2)
  })
})
