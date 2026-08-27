import { get, put } from './client'
import { AprendizajeConfigSchema } from '../types/schemas'
import type { AprendizajeConfig } from '../types'

export function getAprendizaje(): Promise<AprendizajeConfig> {
  return get('/config/aprendizaje', AprendizajeConfigSchema)
}

export function putAprendizaje(umbralUsuarioNuevoTotalEvents: number): Promise<AprendizajeConfig> {
  return put('/config/aprendizaje', AprendizajeConfigSchema, {
    umbral_usuario_nuevo_total_events: umbralUsuarioNuevoTotalEvents,
  })
}
