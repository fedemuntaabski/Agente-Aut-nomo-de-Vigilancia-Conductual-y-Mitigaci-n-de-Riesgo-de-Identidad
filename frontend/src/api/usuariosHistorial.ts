import { get } from './client'
import { UsuariosHistorialOutSchema } from '../types/schemas'
import type { UsuariosHistorialOut } from '../types'

export function getUsuariosHistorial(): Promise<UsuariosHistorialOut> {
  return get('/usuarios/historial', UsuariosHistorialOutSchema)
}
