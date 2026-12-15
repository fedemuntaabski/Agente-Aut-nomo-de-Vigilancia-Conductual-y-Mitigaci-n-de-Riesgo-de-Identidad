import { get, put } from './client'
import { ReentrenamientoConfigSchema } from '../types/schemas'
import type { ReentrenamientoConfig } from '../types'

export function getReentrenamiento(): Promise<ReentrenamientoConfig> {
  return get('/config/reentrenamiento', ReentrenamientoConfigSchema)
}

export function putReentrenamiento(
  periodoDias: number,
  ventanaHoraria: string | null,
): Promise<ReentrenamientoConfig> {
  return put('/config/reentrenamiento', ReentrenamientoConfigSchema, {
    periodo_dias: periodoDias,
    ventana_horaria: ventanaHoraria,
  })
}
