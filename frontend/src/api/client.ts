import type { z } from 'zod'

const API_URL = import.meta.env.VITE_API_URL as string
const API_KEY = import.meta.env.VITE_SCORING_API_KEY as string | undefined

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(API_KEY ? { 'X-API-Key': API_KEY } : {}),
      ...init?.headers,
    },
  })
  if (!res.ok) {
    const detail = await res.json().catch(() => null)
    throw new ApiError(res.status, detail?.detail ?? res.statusText)
  }
  return schema.parse(await res.json())
}

export function get<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  return request(path, schema)
}

export function put<T>(path: string, schema: z.ZodType<T>, body: unknown): Promise<T> {
  return request(path, schema, { method: 'PUT', body: JSON.stringify(body) })
}
