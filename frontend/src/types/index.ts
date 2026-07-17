import type { z } from 'zod'
import type {
  EventoScoreOutSchema,
  UsuarioResumenSchema,
  UsuariosListOutSchema,
  UmbralesConfigSchema,
  HealthStatusSchema,
} from './schemas'

export type Nivel = 'bajo' | 'medio' | 'alto' | 'critico' | null
export type Cobertura = 'completa' | 'parcial' | 'sin_score'

export type EventoScoreOut = z.infer<typeof EventoScoreOutSchema>
export type UsuarioResumen = z.infer<typeof UsuarioResumenSchema>
export type UsuariosListOut = z.infer<typeof UsuariosListOutSchema>
export type UmbralesConfig = z.infer<typeof UmbralesConfigSchema>
export type HealthStatus = z.infer<typeof HealthStatusSchema>
