import { get } from './client'
import { HealthStatusSchema } from '../types/schemas'
import type { HealthStatus } from '../types'

export function getHealth(): Promise<HealthStatus> {
  return get('/health', HealthStatusSchema)
}
