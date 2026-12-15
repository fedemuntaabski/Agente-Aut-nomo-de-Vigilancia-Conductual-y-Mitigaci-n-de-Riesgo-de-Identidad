import { del, get } from './client'
import { UsuariosListOutSchema } from '../types/schemas'
import type { UsuariosListOut } from '../types'

export function getUsuarios(params: { limit: number; offset: number }): Promise<UsuariosListOut> {
  const query = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
  return get(`/usuarios?${query}`, UsuariosListOutSchema)
}

// DEMO/DEV-ONLY: ver comentario en client.ts (del). Borra scoring:{uid} +
// eventos recientes + historial_scores en Postgres (routes.py: delete_usuario).
// Sacar junto con el resto de esta feature antes de producto final.
export function deleteUsuario(uid: string): Promise<void> {
  return del(`/usuarios/${encodeURIComponent(uid)}`)
}
