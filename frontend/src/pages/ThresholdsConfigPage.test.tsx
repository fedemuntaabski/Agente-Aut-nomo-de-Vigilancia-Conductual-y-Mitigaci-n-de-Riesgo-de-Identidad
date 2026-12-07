import { afterEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ThresholdsConfigPage from './ThresholdsConfigPage'
import { llamadas, mockApi, renderPagina, RespuestaHttp } from '../test/api'
import { UMBRALES } from '../test/fixtures/datos'
import { setDashboardRole } from '../lib/dashboardAuth'

afterEach(() => {
  vi.unstubAllGlobals()
})

const ACCIONES = { bajo: 'alertar', medio: 'alertar', alto: 'denegar_carpeta', critico: 'terminar_y_denegar' }
const NOTIF = { emails_admin: ['soc@empresa.com'], notif_niveles: { bajo: false, medio: false, alto: true, critico: true } }
const IAM = {
  proveedores: [
    { nombre: 'socio', tipo: 'keycloak', base_url: 'http://keycloak:8080', realm: 'ueba', client_id: 'ueba-api', secret_env: 'KEYCLOAK_CLIENT_SECRET', tenant: '', secret_definido: true },
  ],
  origen: 'entorno',
  iam_provider_env: 'keycloak',
}

function apiConfig(extra: Record<string, unknown> = {}) {
  return mockApi({
    'GET /config/umbrales': UMBRALES,
    'PUT /config/umbrales': (body: unknown) => body,
    'GET /config/acciones': ACCIONES,
    'PUT /config/acciones': (body: unknown) => body,
    'GET /config/reentrenamiento': { periodo_dias: 30, reentrenamiento_automatico: false, ventana_horaria: null, nota: '' },
    'PUT /config/reentrenamiento': (b: { periodo_dias: number; ventana_horaria: string | null }) => ({
      ...b,
      reentrenamiento_automatico: false,
      nota: '',
    }),
    'GET /config/reentrenamiento-log': { items: [], postgres_ok: true },
    'POST /config/reentrenamiento-log': (body: unknown) => body,
    'GET /config/notificaciones': NOTIF,
    'PUT /config/notificaciones': (body: unknown) => body,
    'GET /config/aprendizaje': { umbral_usuario_nuevo_total_events: 20 },
    'PUT /config/aprendizaje': (body: unknown) => body,
    'GET /config/iam': IAM,
    'PUT /config/iam': (b: { proveedores: unknown[] }) => ({ ...IAM, ...b, origen: 'redis' }),
    'POST /config/iam/probar': { resultados: [{ proveedor: 'socio', ok: true, ms: 18, error: null }] },
    ...extra,
  })
}

describe('ThresholdsConfigPage', () => {
  it('carga todas las secciones y guarda cada una contra su endpoint', async () => {
    setDashboardRole('admin')
    const fetch = apiConfig()
    renderPagina(<ThresholdsConfigPage />)

    expect(await screen.findByText('Configuración de umbrales')).toBeInTheDocument()
    // IAM desplegado por entorno: se prueba la conexion al abrir.
    expect(await screen.findByText(/OK · /)).toHaveTextContent('OK · socio · 18 ms')
    expect(screen.queryByText(/Modo solo lectura/)).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar umbrales' }))
    expect(await screen.findByText('Umbrales guardados.')).toBeInTheDocument()

    await userEvent.click(await screen.findByRole('button', { name: 'Guardar acciones' }))
    expect(await screen.findByText('Acciones guardadas.')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar periodicidad' }))
    expect(await screen.findByText('Periodicidad guardada.')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar umbral' }))
    expect(await screen.findByText('Umbral guardado.')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar notificaciones' }))
    expect(await screen.findByText('Emails guardados.')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar proveedores' }))
    expect(await screen.findByText(/Configuración guardada desde el dashboard/)).toBeInTheDocument()

    expect(llamadas(fetch, 'PUT /config/umbrales')).toEqual([UMBRALES])
    expect(llamadas(fetch, 'PUT /config/acciones')).toEqual([ACCIONES])
    expect(llamadas(fetch, 'PUT /config/reentrenamiento')).toEqual([{ periodo_dias: 30, ventana_horaria: null }])
    expect(llamadas(fetch, 'PUT /config/aprendizaje')).toEqual([{ umbral_usuario_nuevo_total_events: 20 }])
    expect(llamadas(fetch, 'PUT /config/notificaciones')).toEqual([NOTIF])
    expect(llamadas(fetch, 'PUT /config/iam')).toEqual([{ proveedores: IAM.proveedores }])
  })

  it('registra un reentrenamiento y recarga el log', async () => {
    const entrada = { fecha: '2026-12-01', cantidad_eventos: 1500, variacion_metrica: 'precision 0.80 -> 0.83', actor: 'admin', timestamp: '2026-12-01T10:00:00+00:00' }
    let items: unknown[] = []
    const fetch = apiConfig({
      'GET /config/reentrenamiento-log': () => ({ items, postgres_ok: true }),
      'POST /config/reentrenamiento-log': (body: unknown) => {
        items = [entrada]
        return body
      },
    })
    const { container } = renderPagina(<ThresholdsConfigPage />)
    expect(await screen.findByText('Sin reentrenamientos registrados.')).toBeInTheDocument()

    const fecha = container.querySelector('input[type="date"]') as HTMLInputElement
    await userEvent.type(fecha, '2026-12-01')
    await userEvent.type(screen.getByPlaceholderText(/AUC/), 'precision 0.80 -> 0.83')
    await userEvent.click(screen.getByRole('button', { name: 'Registrar reentrenamiento' }))

    expect(await screen.findByText('precision 0.80 -> 0.83')).toBeInTheDocument()
    expect(llamadas(fetch, 'POST /config/reentrenamiento-log')).toEqual([
      { fecha: '2026-12-01', cantidad_eventos: 0, variacion_metrica: 'precision 0.80 -> 0.83' },
    ])
  })

  it('un 403 como admin explica que falta la clave de administrador', async () => {
    setDashboardRole('admin')
    apiConfig({ 'PUT /config/umbrales': new RespuestaHttp(403, { detail: 'Forbidden' }) })
    renderPagina(<ThresholdsConfigPage />)
    await userEvent.click(await screen.findByRole('button', { name: 'Guardar umbrales' }))
    expect(await screen.findByText(/la clave de administrador del dashboard falta o no es válida/)).toBeInTheDocument()
  })

  it('otros errores de guardado se muestran tal cual', async () => {
    apiConfig({ 'PUT /config/acciones': new RespuestaHttp(422, { detail: [{ msg: 'accion invalida' }] }) })
    renderPagina(<ThresholdsConfigPage />)
    await userEvent.click(await screen.findByRole('button', { name: 'Guardar acciones' }))
    expect(await screen.findByText('accion invalida')).toBeInTheDocument()
  })

  it('con rol operador queda en solo lectura y no prueba el IAM', async () => {
    setDashboardRole('operador')
    const fetch = apiConfig()
    renderPagina(<ThresholdsConfigPage />)
    expect(await screen.findByText(/Modo solo lectura/)).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Guardar proveedores' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Guardar umbrales' })).toBeDisabled()
    expect(llamadas(fetch, 'POST /config/iam/probar')).toHaveLength(0)
  })

  it('si fallan las secciones secundarias muestra el error en cada tarjeta', async () => {
    apiConfig({
      'GET /config/acciones': new RespuestaHttp(500, { detail: 'acciones no disponibles' }),
      'GET /config/reentrenamiento': new RespuestaHttp(500, { detail: 'reentrenamiento no disponible' }),
      'GET /config/aprendizaje': new RespuestaHttp(500, { detail: 'aprendizaje no disponible' }),
      'GET /config/notificaciones': new RespuestaHttp(500, { detail: 'notificaciones no disponibles' }),
      'GET /config/iam': new RespuestaHttp(500, { detail: 'iam no disponible' }),
      'GET /config/reentrenamiento-log': new RespuestaHttp(500, { detail: 'log caido' }),
    })
    renderPagina(<ThresholdsConfigPage />)
    for (const texto of [
      'acciones no disponibles',
      'reentrenamiento no disponible',
      'aprendizaje no disponible',
      'notificaciones no disponibles',
      'iam no disponible',
      'No se pudo cargar el log de reentrenamientos.',
    ]) {
      expect(await screen.findByText(texto)).toBeInTheDocument()
    }
  })

  it('si fallan los umbrales muestra el error de la pagina', async () => {
    apiConfig({ 'GET /config/umbrales': new RespuestaHttp(500, { detail: 'umbrales no disponibles' }) })
    renderPagina(<ThresholdsConfigPage />)
    await waitFor(() => expect(screen.getByText('umbrales no disponibles')).toBeInTheDocument())
  })
})
