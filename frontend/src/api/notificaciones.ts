import { get, put } from './client'
import { NotificacionesConfigSchema } from '../types/schemas'
import type { NotificacionesConfig } from '../types'

export function getNotificaciones(): Promise<NotificacionesConfig> {
  return get('/config/notificaciones', NotificacionesConfigSchema)
}

export function putNotificaciones(config: NotificacionesConfig): Promise<NotificacionesConfig> {
  return put('/config/notificaciones', NotificacionesConfigSchema, config)
}
