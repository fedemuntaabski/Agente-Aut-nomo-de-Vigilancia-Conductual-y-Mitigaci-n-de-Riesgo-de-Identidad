import { get } from './client'
import { HistorialScoresOutSchema } from '../types/schemas'
import type { HistorialScoresOut } from '../types'

export function getUserHistorial(uid: string): Promise<HistorialScoresOut> {
  return get(`/usuarios/${encodeURIComponent(uid)}/historial`, HistorialScoresOutSchema)
}
