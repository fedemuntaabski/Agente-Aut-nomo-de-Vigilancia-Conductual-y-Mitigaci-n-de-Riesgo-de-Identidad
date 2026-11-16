import { afterEach, describe, expect, it, vi } from 'vitest'
import { z } from 'zod'
import { ApiError, del, get, logout, post, postWithKey, put } from './client'
import { getDashboardRole, setDashboardKey, setDashboardRole } from '../lib/dashboardAuth'

const Schema = z.object({ ok: z.boolean() })

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), { status, statusText: `S${status}` }),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

function headersDe(fn: ReturnType<typeof vi.fn>): Record<string, string> {
  return fn.mock.calls[0][1].headers
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('client', () => {
  it('get manda el token de sesion como X-API-Key y quita la barra final de la URL base', async () => {
    setDashboardKey('tok-1')
    const fn = mockFetch(200, { ok: true })
    await expect(get('/salud', Schema)).resolves.toEqual({ ok: true })
    expect(fn.mock.calls[0][0]).toBe('http://api.test/salud')
    expect(headersDe(fn)['X-API-Key']).toBe('tok-1')
    expect(headersDe(fn)['Content-Type']).toBe('application/json')
  })

  it('post (login) no manda X-API-Key aunque haya sesion', async () => {
    setDashboardKey('tok-1')
    const fn = mockFetch(200, { ok: true })
    await post('/auth/login', Schema, { u: 'a' })
    expect(headersDe(fn)['X-API-Key']).toBeUndefined()
    expect(fn.mock.calls[0][1]).toMatchObject({ method: 'POST', body: '{"u":"a"}' })
  })

  it('put y postWithKey mandan el metodo, el cuerpo y el token', async () => {
    setDashboardKey('tok-2')
    const fn = vi.fn().mockImplementation(async () => new Response(JSON.stringify({ ok: true }), { status: 200 }))
    vi.stubGlobal('fetch', fn)
    await put('/config/umbrales', Schema, { a: 1 })
    await postWithKey('/config/auditoria', Schema, { b: 2 })
    expect(fn.mock.calls.map((c) => c[1].method)).toEqual(['PUT', 'POST'])
    expect(fn.mock.calls.every((c) => c[1].headers['X-API-Key'] === 'tok-2')).toBe(true)
  })

  it('un error HTTP produce ApiError con el codigo y el detail string', async () => {
    mockFetch(409, { detail: 'conflicto' })
    const err = await get('/x', Schema).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(409)
    expect(err.message).toBe('conflicto')
  })

  it('un 422 con detail en lista junta los msg; sin cuerpo usa el statusText', async () => {
    mockFetch(422, { detail: [{ msg: 'campo a' }, { msg: 'campo b' }] })
    await expect(get('/x', Schema)).rejects.toThrow('campo a; campo b')
    mockFetch(500, undefined)
    await expect(get('/x', Schema)).rejects.toThrow('S500')
  })

  it('un 401 con token limpia la sesion, marca la sesion vencida y redirige a /login', async () => {
    setDashboardKey('tok-3')
    setDashboardRole('admin')
    const replace = vi.fn()
    vi.stubGlobal('location', { ...window.location, replace })
    mockFetch(401, { detail: 'vencida' })
    await expect(get('/x', Schema)).rejects.toBeInstanceOf(ApiError)
    expect(replace).toHaveBeenCalledWith('/login')
    expect(getDashboardRole()).toBeUndefined()
    expect(sessionStorage.getItem('ueba-sesion-vencida')).toBe('1')
  })

  it('un 401 sin token (login fallido) no redirige', async () => {
    const replace = vi.fn()
    vi.stubGlobal('location', { ...window.location, replace })
    mockFetch(401, { detail: 'credenciales' })
    await expect(post('/auth/login', Schema, {})).rejects.toThrow('credenciales')
    expect(replace).not.toHaveBeenCalled()
  })

  it('una respuesta que no cumple el esquema zod falla', async () => {
    mockFetch(200, { ok: 'si' })
    await expect(get('/x', Schema)).rejects.toBeInstanceOf(z.ZodError)
  })

  it('del manda DELETE con token y propaga el error', async () => {
    setDashboardKey('tok-4')
    const fn = mockFetch(204, undefined)
    await del('/usuarios/u1')
    expect(fn.mock.calls[0][1]).toMatchObject({ method: 'DELETE', headers: { 'X-API-Key': 'tok-4' } })
    mockFetch(404, { detail: 'no existe' })
    await expect(del('/usuarios/u2')).rejects.toThrow('no existe')
  })

  it('logout sin sesion no llama a la API y con sesion ignora el error de red', async () => {
    const fn = mockFetch(200, {})
    await logout()
    expect(fn).not.toHaveBeenCalled()
    setDashboardKey('tok-5')
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('red')))
    await expect(logout()).resolves.toBeUndefined()
  })
})
