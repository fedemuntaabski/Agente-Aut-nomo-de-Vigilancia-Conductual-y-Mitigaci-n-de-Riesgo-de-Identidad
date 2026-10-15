import { get, put, postWithKey } from './client'
import { IAMConfigSchema, IAMProbarOutSchema } from '../types/schemas'
import type { IAMConfig, IAMProbarOut, IAMProveedor } from '../types'

export function getIam(): Promise<IAMConfig> {
  return get('/config/iam', IAMConfigSchema)
}

export function putIam(proveedores: IAMProveedor[]): Promise<IAMConfig> {
  return put('/config/iam', IAMConfigSchema, { proveedores })
}

export function probarIam(): Promise<IAMProbarOut> {
  return postWithKey('/config/iam/probar', IAMProbarOutSchema, {})
}
