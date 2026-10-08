import { beforeEach, describe, expect, it, vi } from 'vitest'
import { z } from 'zod'
import { ApiError, del, get, post, postWithKey, put } from './client'
import { setDashboardKey } from '../lib/dashboardAuth'

const Schema = z.object({ ok: z.boolean() })

function respuesta(status: number, body?: unknown, statusText = '') {
  const texto = body === undefined ? null : typeof body === 'string' ? body : JSON.stringify(body)
  return new Response(texto, { status, statusText })
}

function stubFetch(...respuestas: Response[]) {
  const fetchMock = vi.fn<typeof fetch>()
  for (const r of respuestas) fetchMock.mockResolvedValueOnce(r)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function headersDe(fetchMock: ReturnType<typeof stubFetch>, i = 0): Record<string, string> {
  return fetchMock.mock.calls[i][1]!.headers as Record<string, string>
}

beforeEach(() => sessionStorage.clear())

describe('armado de la request', () => {
  it('get: base URL sin barra final, Content-Type y X-API-Key si hay key', async () => {
    setDashboardKey('k1')
    const f = stubFetch(respuesta(200, { ok: true }))
    await expect(get('/health', Schema)).resolves.toEqual({ ok: true })
    // VITE_API_URL de test es 'http://api.test/' (con barra): se recorta.
    expect(f.mock.calls[0][0]).toBe('http://api.test/health')
    expect(headersDe(f)).toEqual({ 'Content-Type': 'application/json', 'X-API-Key': 'k1' })
  })

  it('sin key no se manda X-API-Key', async () => {
    const f = stubFetch(respuesta(200, { ok: true }), respuesta(200, { ok: true }), respuesta(200, { ok: true }))
    await get('/a', Schema)
    await put('/b', Schema, { x: 1 })
    await postWithKey('/c', Schema, { x: 1 })
    for (let i = 0; i < 3; i++) expect(headersDe(f, i)).toEqual({ 'Content-Type': 'application/json' })
  })

  it('put y postWithKey: metodo, body JSON y key', async () => {
    setDashboardKey('k1')
    const f = stubFetch(respuesta(200, { ok: true }), respuesta(200, { ok: true }))
    await put('/config/x', Schema, { a: [0, 40] })
    await postWithKey('/config/y', Schema, { b: 2 })
    expect(f.mock.calls[0][1]).toMatchObject({ method: 'PUT', body: '{"a":[0,40]}' })
    expect(f.mock.calls[1][1]).toMatchObject({ method: 'POST', body: '{"b":2}' })
    expect(headersDe(f, 0)['X-API-Key']).toBe('k1')
    expect(headersDe(f, 1)['X-API-Key']).toBe('k1')
  })

  it('post (login) nunca manda la key aunque exista', async () => {
    setDashboardKey('k1')
    const f = stubFetch(respuesta(200, { ok: true }))
    await post('/auth/login', Schema, { username: 'u', password: 'p' })
    expect(f.mock.calls[0][1]).toMatchObject({ method: 'POST', body: '{"username":"u","password":"p"}' })
    expect(headersDe(f)).toEqual({ 'Content-Type': 'application/json' })
  })

  it('del: DELETE con key y 204 sin body', async () => {
    setDashboardKey('k1')
    const f = stubFetch(respuesta(204))
    await expect(del('/usuarios/a')).resolves.toBeUndefined()
    expect(f.mock.calls[0][1]).toEqual({ method: 'DELETE', headers: { 'X-API-Key': 'k1' } })
  })

  it('del sin key: headers vacios', async () => {
    const f = stubFetch(respuesta(204))
    await del('/usuarios/a')
    expect(headersDe(f)).toEqual({})
  })
})

describe('errores', () => {
  async function error(p: Promise<unknown>): Promise<ApiError> {
    const e = await p.then(
      () => null,
      (err: unknown) => err,
    )
    expect(e).toBeInstanceOf(ApiError)
    return e as ApiError
  }

  it.each([
    [401, 'API key invalida o ausente'],
    [403, 'Se requiere la key de administrador'],
  ])('%i con detail string: ApiError con status y mensaje del backend', async (status, detail) => {
    stubFetch(respuesta(status, { detail }, 'Unauthorized'))
    const e = await error(get('/x', Schema))
    expect(e.status).toBe(status)
    expect(e.message).toBe(detail)
  })

  it('422 de validacion: une los msg de la lista con "; "', async () => {
    stubFetch(
      respuesta(422, {
        detail: [
          { loc: ['body', 'periodo_dias'], msg: 'Input should be a valid integer' },
          { loc: ['body'], msg: 'Field required' },
          { loc: ['body'] },
        ],
      }),
    )
    const e = await error(put('/config/reentrenamiento', Schema, {}))
    expect(e.status).toBe(422)
    expect(e.message).toBe('Input should be a valid integer; Field required')
  })

  it('422 con lista sin msg: cae a statusText', async () => {
    stubFetch(respuesta(422, { detail: [{ loc: [] }] }, 'Unprocessable Entity'))
    expect((await error(get('/x', Schema))).message).toBe('Unprocessable Entity')
  })

  it('body no JSON: cae a statusText', async () => {
    stubFetch(respuesta(500, '<html>Internal</html>', 'Internal Server Error'))
    const e = await error(get('/x', Schema))
    expect(e.status).toBe(500)
    expect(e.message).toBe('Internal Server Error')
  })

  it('del con error: mismo formato', async () => {
    stubFetch(respuesta(403, { detail: 'solo admin' }))
    const e = await error(del('/usuarios/a'))
    expect([e.status, e.message]).toEqual([403, 'solo admin'])
  })

  it('200 con body que no cumple el schema: rechaza con ZodError', async () => {
    stubFetch(respuesta(200, { ok: 'si' }))
    await expect(get('/x', Schema)).rejects.toBeInstanceOf(z.ZodError)
  })
})
