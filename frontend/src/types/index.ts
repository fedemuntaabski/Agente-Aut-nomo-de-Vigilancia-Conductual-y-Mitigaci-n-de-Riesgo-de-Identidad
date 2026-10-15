import type { z } from 'zod'
import type {
  FeatureContribucionSchema,
  EventoScoreOutSchema,
  UsuarioResumenSchema,
  UsuariosListOutSchema,
  UsuarioHistorialItemSchema,
  UsuariosHistorialOutSchema,
  HistorialScoreItemSchema,
  HistorialScoresOutSchema,
  EventoRecienteItemSchema,
  EventosRecientesOutSchema,
  UmbralesConfigSchema,
  AccionesConfigSchema,
  ReentrenamientoConfigSchema,
  AprendizajeConfigSchema,
  IAMConfigSchema,
  IAMProbarOutSchema,
  IAMProveedorSchema,
  NotificacionesConfigSchema,
  HealthStatusSchema,
  LoginOutSchema,
  AuditoriaEntryOutSchema,
  AuditoriaListOutSchema,
  ReentrenamientoLogEntryInSchema,
  ReentrenamientoLogEntryOutSchema,
  ReentrenamientoLogListOutSchema,
} from './schemas'

/** RF-13: nombre de nivel arbitrario definido por el admin (3-6 niveles),
 * ver types/schemas.ts NivelSchema. */
export type Nivel = string | null
export type Cobertura = 'completa' | 'parcial' | 'sin_score'

export type FeatureContribucion = z.infer<typeof FeatureContribucionSchema>
export type EventoScoreOut = z.infer<typeof EventoScoreOutSchema>
export type UsuarioResumen = z.infer<typeof UsuarioResumenSchema>
export type UsuariosListOut = z.infer<typeof UsuariosListOutSchema>
export type UsuarioHistorialItem = z.infer<typeof UsuarioHistorialItemSchema>
export type UsuariosHistorialOut = z.infer<typeof UsuariosHistorialOutSchema>
export type HistorialScoreItem = z.infer<typeof HistorialScoreItemSchema>
export type HistorialScoresOut = z.infer<typeof HistorialScoresOutSchema>
export type EventoRecienteItem = z.infer<typeof EventoRecienteItemSchema>
export type EventosRecientesOut = z.infer<typeof EventosRecientesOutSchema>
export type UmbralesConfig = z.infer<typeof UmbralesConfigSchema>
export type AccionesConfig = z.infer<typeof AccionesConfigSchema>
export type ReentrenamientoConfig = z.infer<typeof ReentrenamientoConfigSchema>
export type AprendizajeConfig = z.infer<typeof AprendizajeConfigSchema>
export type IAMConfig = z.infer<typeof IAMConfigSchema>
export type IAMProveedor = z.infer<typeof IAMProveedorSchema>
export type IAMProbarOut = z.infer<typeof IAMProbarOutSchema>
export type NotificacionesConfig = z.infer<typeof NotificacionesConfigSchema>
export type HealthStatus = z.infer<typeof HealthStatusSchema>
export type LoginOut = z.infer<typeof LoginOutSchema>
export type AuditoriaEntryOut = z.infer<typeof AuditoriaEntryOutSchema>
export type AuditoriaListOut = z.infer<typeof AuditoriaListOutSchema>
export type ReentrenamientoLogEntryIn = z.infer<typeof ReentrenamientoLogEntryInSchema>
export type ReentrenamientoLogEntryOut = z.infer<typeof ReentrenamientoLogEntryOutSchema>
export type ReentrenamientoLogListOut = z.infer<typeof ReentrenamientoLogListOutSchema>
