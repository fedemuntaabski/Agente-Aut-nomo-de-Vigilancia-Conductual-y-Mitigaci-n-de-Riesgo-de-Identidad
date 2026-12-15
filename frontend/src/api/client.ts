import type { z } from 'zod'
import { getDashboardKey, marcarSesionVencida } from '../lib/dashboardAuth'

const API_URL = (import.meta.env.VITE_API_URL as string).replace(/\/+$/, '')

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

// FastAPI devuelve `detail` como string (HTTPException) o como lista de objetos
// {msg, loc} (422 de validación); una lista pasada a Error se vería "[object Object]".
function detailToMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const msgs = detail.map((d) => (typeof d?.msg === 'string' ? d.msg : null)).filter(Boolean)
    if (msgs.length > 0) return msgs.join('; ')
  }
  return fallback
}

// Único punto para el 401 del dashboard: con token enviado, el 401 es sesión
// vencida o cerrada (no credenciales: /auth/login va sin X-API-Key). Recarga a
// /login, que también descarta la caché de React Query.
function verificarSesion(res: Response, conKey: boolean): void {
  if (res.status === 401 && conKey) {
    marcarSesionVencida()
    window.location.replace('/login')
  }
}

async function request<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...init?.headers,
    },
  })
  if (!res.ok) {
    verificarSesion(res, Boolean((init?.headers as Record<string, string> | undefined)?.['X-API-Key']))
    const detail = await res.json().catch(() => null)
    throw new ApiError(res.status, detailToMessage(detail?.detail, res.statusText))
  }
  return schema.parse(await res.json())
}

// DEMO/DEV-ONLY: soporta DELETE /usuarios/{uid} (herramienta de limpieza para
// pruebas, ver routes.py). Sin schema porque la respuesta es 204 sin body.
// Sacar junto con el botón de UserDetailPage.tsx antes de producto final.
export async function del(path: string): Promise<void> {
  const key = getDashboardKey()
  const res = await fetch(`${API_URL}${path}`, {
    method: 'DELETE',
    headers: key ? { 'X-API-Key': key } : {},
  })
  if (!res.ok) {
    verificarSesion(res, Boolean(key))
    const detail = await res.json().catch(() => null)
    throw new ApiError(res.status, detailToMessage(detail?.detail, res.statusText))
  }
}

// Mismo tier dashboard que las rutas de escritura: el backend gatea todas las
// rutas de lectura con require_api_key (auth.py), que acepta la key de admin
// como superset.
export function get<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  const key = getDashboardKey()
  return request(path, schema, {
    headers: key ? { 'X-API-Key': key } : {},
  })
}

// Key leída en cada llamada (sessionStorage, no horneada en el bundle) para las 3
// rutas de escritura del tier dashboard.
export function put<T>(path: string, schema: z.ZodType<T>, body: unknown): Promise<T> {
  const key = getDashboardKey()
  return request(path, schema, {
    method: 'PUT',
    body: JSON.stringify(body),
    headers: key ? { 'X-API-Key': key } : {},
  })
}

// Sin X-API-Key: se usa para /auth/login, previo a tener una key.
export function post<T>(path: string, schema: z.ZodType<T>, body: unknown): Promise<T> {
  return request(path, schema, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

// Invalida el token de sesión en la API. Errores ignorados: el cierre de sesión
// local (clearDashboardKey) ocurre igual.
export async function logout(): Promise<void> {
  const key = getDashboardKey()
  if (!key) return
  await fetch(`${API_URL}/auth/logout`, {
    method: 'POST',
    headers: { 'X-API-Key': key },
  }).catch(() => undefined)
}

// Mismo tier dashboard que `put`: para POSTs de escritura autenticados
// (ej. /config/auditoria) que no son /auth/login.
export function postWithKey<T>(path: string, schema: z.ZodType<T>, body: unknown): Promise<T> {
  const key = getDashboardKey()
  return request(path, schema, {
    method: 'POST',
    body: JSON.stringify(body),
    headers: key ? { 'X-API-Key': key } : {},
  })
}
