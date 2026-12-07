import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import LoginPage from './LoginPage'
import App from '../App'
import { llamadas, mockApi, renderPagina, RespuestaHttp } from '../test/api'
import { getDashboardKey, getDashboardRole, marcarSesionVencida, setDashboardKey, setDashboardRole } from '../lib/dashboardAuth'

afterEach(() => {
  vi.unstubAllGlobals()
})

async function ingresar(usuario: string, clave: string) {
  await userEvent.type(screen.getByPlaceholderText('Usuario'), usuario)
  await userEvent.type(screen.getByPlaceholderText('Contraseña'), clave)
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
}

const login = () => renderPagina(<LoginPage />, { ruta: '/login', patron: '/login' })

describe('LoginPage', () => {
  it('con credenciales validas guarda rol y token y entra al dashboard', async () => {
    const fetch = mockApi({ 'POST /auth/login': { role: 'admin', api_key: 'tok-sesion' } })
    login()
    await ingresar('  admin ', 'secreto')
    expect(await screen.findByTestId('ubicacion')).toHaveTextContent(/^\/$/)
    expect(getDashboardRole()).toBe('admin')
    expect(getDashboardKey()).toBe('tok-sesion')
    expect(llamadas(fetch, 'POST /auth/login')).toEqual([{ username: 'admin', password: 'secreto' }])
  })

  it('sin usuario o contraseña no llama a la API', async () => {
    const fetch = mockApi({})
    login()
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(llamadas(fetch, 'POST /auth/login')).toHaveLength(0)
  })

  it.each([
    [new RespuestaHttp(401, { detail: 'credenciales' }), 'Usuario o contraseña inválidos.'],
    [new RespuestaHttp(502), 'La API respondió con un error (502). Probá de nuevo en unos segundos.'],
  ])('traduce el error de login a un mensaje accionable', async (resp, mensaje) => {
    mockApi({ 'POST /auth/login': resp })
    login()
    await ingresar('operador', 'mal')
    expect(await screen.findByText(mensaje)).toBeInTheDocument()
  })

  it('un fallo de red sugiere revisar la URL de la API', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    login()
    await ingresar('admin', 'x')
    expect(await screen.findByText(/No se pudo conectar con la API/)).toBeInTheDocument()
  })

  it('avisa una sola vez que la sesion vencio', () => {
    marcarSesionVencida()
    login()
    expect(screen.getByText('La sesión venció; volvé a iniciar sesión.')).toBeInTheDocument()
    expect(sessionStorage.getItem('ueba-sesion-vencida')).toBeNull()
  })

  it('con sesion activa redirige directo al dashboard', async () => {
    setDashboardRole('operador')
    login()
    expect(await screen.findByTestId('ubicacion')).toHaveTextContent(/^\/$/)
  })
})

describe('App', () => {
  it('Salir invalida la sesion en la API, limpia el storage y vuelve al login', async () => {
    setDashboardRole('admin')
    setDashboardKey('tok-1')
    const fetch = mockApi({
      'GET /health': { status: 'healthy', artefactos_cargados: true, redis_ok: true, detalle: {} },
      'GET /config/umbrales': new RespuestaHttp(500),
      'POST /auth/logout': new RespuestaHttp(204),
    })
    window.history.pushState({}, '', '/salud')
    render(<App />)
    expect(await screen.findByText('Saludable')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Salir' }))
    await waitFor(() => expect(window.location.pathname).toBe('/login'))
    expect(llamadas(fetch, 'POST /auth/logout')).toHaveLength(1)
    expect(getDashboardRole()).toBeUndefined()
    expect(screen.getByRole('button', { name: 'Entrar' })).toBeInTheDocument()
  })

  it('el boton de notificaciones pide permiso con un click y refleja la respuesta', async () => {
    setDashboardRole('admin')
    let pedidos = 0
    vi.stubGlobal(
      'Notification',
      class {
        static permission = 'default'
        static requestPermission = async () => {
          pedidos++
          return 'granted'
        }
      },
    )
    mockApi({ 'GET /health': { status: 'healthy', artefactos_cargados: true, redis_ok: true, detalle: {} } })
    window.history.pushState({}, '', '/salud')
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: 'Activar notificaciones de escritorio para la demo' }))
    expect(await screen.findByRole('button', { name: 'Notificaciones de escritorio activas' })).toBeDisabled()
    expect(pedidos).toBe(1)
  })
})
