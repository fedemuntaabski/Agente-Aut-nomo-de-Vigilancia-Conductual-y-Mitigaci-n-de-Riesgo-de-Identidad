import { get, put } from './client'
import { UmbralesConfigSchema } from '../types/schemas'
import type { UmbralesConfig } from '../types'

export function getUmbrales(): Promise<UmbralesConfig> {
  return get('/config/umbrales', UmbralesConfigSchema)
}

export function putUmbrales(config: UmbralesConfig): Promise<UmbralesConfig> {
  return put('/config/umbrales', UmbralesConfigSchema, config)
}
