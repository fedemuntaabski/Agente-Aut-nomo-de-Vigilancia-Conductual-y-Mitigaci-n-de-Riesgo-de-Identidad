import { vi } from 'vitest'
import { render } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import type { ReactElement } from 'react'
import DemoNotificationsProvider from '../components/DemoNotificationsProvider'
import Ubicacion from './Ubicacion'

/** Respuesta HTTP con codigo distinto de 200 (o sin cuerpo). */
export class RespuestaHttp {
  status: number
  body: unknown
  constructor(status: number, body?: unknown) {
    this.status = status
    this.body = body
  }
}

type Handler = unknown | ((body: unknown) => unknown)

/** Reemplaza fetch por un router en memoria: las claves son "METODO /ruta" (sin
 * query string). Una ruta sin mock responde 404, asi el test falla visible. */
export function mockApi(rutas: Record<string, Handler>) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const { pathname } = new URL(url)
    const metodo = init?.method ?? 'GET'
    const clave = `${metodo} ${pathname}`
    if (!(clave in rutas)) {
      return new Response(JSON.stringify({ detail: `sin mock: ${clave}` }), { status: 404 })
    }
    const h = rutas[clave]
    const r = typeof h === 'function' ? (h as (b: unknown) => unknown)(init?.body ? JSON.parse(String(init.body)) : undefined) : h
    const { status, body } = r instanceof RespuestaHttp ? r : { status: 200, body: r }
    return new Response(body === undefined ? null : JSON.stringify(body), { status, statusText: `S${status}` })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

/** Llamadas hechas a una ruta ("METODO /ruta"), con el cuerpo parseado. */
export function llamadas(fn: ReturnType<typeof mockApi>, clave: string): unknown[] {
  return fn.mock.calls
    .filter(([url, init]) => `${init?.method ?? 'GET'} ${new URL(url).pathname}` === clave)
    .map(([, init]) => (init?.body ? JSON.parse(String(init.body)) : undefined))
}

/** Renderiza una pagina con React Query, el provider de avisos y el router en
 * `ruta`; cualquier otra ruta muestra la ubicacion actual (para navegaciones). */
export function renderPagina(ui: ReactElement, { ruta = '/', patron = '/' }: { ruta?: string; patron?: string } = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 }, mutations: { retry: false } } })
  const utils = render(
    <QueryClientProvider client={qc}>
      <DemoNotificationsProvider>
        <MemoryRouter initialEntries={[ruta]}>
          <Routes>
            <Route path={patron} element={ui} />
            <Route path="*" element={<Ubicacion />} />
          </Routes>
        </MemoryRouter>
      </DemoNotificationsProvider>
    </QueryClientProvider>,
  )
  return { ...utils, qc }
}
