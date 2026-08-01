import { get, put } from './client'
import { AccionesConfigSchema } from '../types/schemas'
import type { AccionesConfig } from '../types'

export function getAcciones(): Promise<AccionesConfig> {
  return get('/config/acciones', AccionesConfigSchema)
}

export function putAcciones(config: AccionesConfig): Promise<AccionesConfig> {
  return put('/config/acciones', AccionesConfigSchema, config)
}
