import { get } from './client'
import { AuditoriaListOutSchema } from '../types/schemas'
import type { AuditoriaListOut } from '../types'

export function getAuditoria(): Promise<AuditoriaListOut> {
  return get('/config/auditoria', AuditoriaListOutSchema)
}
