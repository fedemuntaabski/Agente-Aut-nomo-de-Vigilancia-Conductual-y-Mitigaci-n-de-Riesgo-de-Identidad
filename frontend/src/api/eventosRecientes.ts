import { get } from './client'
import { EventosRecientesOutSchema } from '../types/schemas'
import type { EventosRecientesOut } from '../types'

export function getUserEventosRecientes(uid: string): Promise<EventosRecientesOut> {
  return get(`/usuarios/${encodeURIComponent(uid)}/eventos-recientes`, EventosRecientesOutSchema)
}
