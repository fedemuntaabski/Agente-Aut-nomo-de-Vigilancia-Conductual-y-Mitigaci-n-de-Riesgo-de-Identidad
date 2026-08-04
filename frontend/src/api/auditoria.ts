import { get, postWithKey } from './client'
import { AuditoriaEntryInSchema, AuditoriaListOutSchema } from '../types/schemas'
import type { AuditoriaEntryIn, AuditoriaListOut } from '../types'

export function getAuditoria(): Promise<AuditoriaListOut> {
  return get('/config/auditoria', AuditoriaListOutSchema)
}

export function postAuditoria(entry: AuditoriaEntryIn): Promise<AuditoriaEntryIn> {
  return postWithKey('/config/auditoria', AuditoriaEntryInSchema, entry)
}
