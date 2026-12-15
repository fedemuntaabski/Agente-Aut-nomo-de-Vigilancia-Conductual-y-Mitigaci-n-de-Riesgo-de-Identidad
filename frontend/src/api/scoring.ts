import { get } from './client'
import { EventoScoreOutSchema } from '../types/schemas'
import type { EventoScoreOut } from '../types'

export function getUserScore(uid: string): Promise<EventoScoreOut> {
  return get(`/usuarios/${encodeURIComponent(uid)}/score`, EventoScoreOutSchema)
}
