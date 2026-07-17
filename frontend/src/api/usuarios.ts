import { get } from './client'
import { UsuariosListOutSchema } from '../types/schemas'
import type { UsuariosListOut } from '../types'

export function getUsuarios(params: { limit: number; offset: number }): Promise<UsuariosListOut> {
  const query = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
  return get(`/usuarios?${query}`, UsuariosListOutSchema)
}
