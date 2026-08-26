import { z } from 'zod'

export const NivelSchema = z.enum(['bajo', 'medio', 'alto', 'critico']).nullable()
export const CoberturaSchema = z.enum(['completa', 'parcial', 'sin_score'])

export const FeatureContribucionSchema = z.object({
  feature: z.string(),
  z_score: z.number(),
  direccion: z.enum(['por_encima', 'por_debajo']),
})

export const EventoScoreOutSchema = z.object({
  uid: z.string(),
  risk_score_hibrido: z.number().nullable(),
  nivel_sugerido: NivelSchema,
  cobertura: CoberturaSchema,
  accion_sugerida: z.string(),
  explicacion: z.array(FeatureContribucionSchema).nullable().optional(),
  en_aprendizaje: z.boolean(),
  total_events: z.number(),
  umbral_aprendizaje: z.number(),
  personal_baseline_n_iso: z.number(),
  personal_baseline_n_lstm: z.number(),
})

export const UsuarioResumenSchema = z.object({
  uid: z.string(),
  risk_score_hibrido: z.number().nullable(),
  nivel_sugerido: NivelSchema,
  cobertura: CoberturaSchema,
  accion_sugerida: z.string().nullable(),
  ultima_actividad: z.string().nullable(),
  en_aprendizaje: z.boolean(),
  total_events: z.number(),
  umbral_aprendizaje: z.number(),
  personal_baseline_n_iso: z.number(),
  personal_baseline_n_lstm: z.number(),
})

export const UsuariosListOutSchema = z.object({
  items: z.array(UsuarioResumenSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
})

export const UsuarioHistorialItemSchema = z.object({
  uid: z.string(),
})

export const UsuariosHistorialOutSchema = z.object({
  items: z.array(UsuarioHistorialItemSchema),
  total: z.number(),
  postgres_ok: z.boolean(),
})

export const HistorialScoreItemSchema = z.object({
  fecha: z.string(),
  risk_score_hibrido: z.number().nullable(),
  nivel_sugerido: NivelSchema,
  cobertura: CoberturaSchema,
  accion_sugerida: z.string(),
})

export const HistorialScoresOutSchema = z.object({
  uid: z.string(),
  items: z.array(HistorialScoreItemSchema),
})

export const EventoRecienteItemSchema = z.object({
  timestamp: z.string(),
  tipo: z.string(),
  risk_score_hibrido: z.number().nullable(),
  nivel_sugerido: NivelSchema,
  accion_id: z.string().nullable(),
  detalle: z.string().nullable().optional(),
})

export const EventosRecientesOutSchema = z.object({
  uid: z.string(),
  items: z.array(EventoRecienteItemSchema),
})

const RangoSchema = z.tuple([z.number(), z.number()])

export const NIVEL_ORDEN = ['bajo', 'medio', 'alto', 'critico'] as const

export const UmbralesConfigSchema = z.object({
  bajo: RangoSchema,
  medio: RangoSchema,
  alto: RangoSchema,
  critico: RangoSchema,
})

/** Replica las reglas de `_validate_umbrales` (api/app/scoring/config_store.py)
 * para dar feedback en el cliente antes de golpear la API, que sigue siendo
 * la fuente de verdad de la validación. */
export const UmbralesConfigWithRulesSchema = UmbralesConfigSchema.superRefine((data, ctx) => {
  const ordered = NIVEL_ORDEN.map((nivel) => data[nivel])

  if (ordered[0][0] !== 0) {
    ctx.addIssue({ code: 'custom', message: "el umbral de 'bajo' debe empezar en 0" })
  }
  ordered.forEach(([low, high], i) => {
    if (low >= high) {
      ctx.addIssue({ code: 'custom', message: `rango invalido en ${NIVEL_ORDEN[i]}: [${low}, ${high})` })
    }
  })
  for (let i = 0; i < ordered.length - 1; i++) {
    const [, high] = ordered[i]
    const [nextLow] = ordered[i + 1]
    if (high !== nextLow) {
      ctx.addIssue({
        code: 'custom',
        message: `los rangos deben ser contiguos, sin huecos ni solapes (${NIVEL_ORDEN[i]}=${high} != ${NIVEL_ORDEN[i + 1]}=${nextLow})`,
      })
    }
  }
  const [, ultimoHigh] = ordered[ordered.length - 1]
  if (ultimoHigh < 100) {
    ctx.addIssue({ code: 'custom', message: "el umbral de 'critico' debe cubrir hasta >=100" })
  }
})

export const ACCION_ID_VALUES = [
  'alertar',
  'terminar_procesos',
  'denegar_carpeta',
  'terminar_y_denegar',
  'suspender_proceso',
  'notificar_admin',
] as const

const AccionIdSchema = z.enum(ACCION_ID_VALUES)

export const AccionesConfigSchema = z.object({
  bajo: AccionIdSchema,
  medio: AccionIdSchema,
  alto: AccionIdSchema,
  critico: AccionIdSchema,
})

export const ReentrenamientoConfigSchema = z.object({
  periodo_dias: z.number(),
  reentrenamiento_automatico: z.boolean(),
  ventana_horaria: z.string().nullable(),
  nota: z.string(),
})

export const PERIODO_REENTRENAMIENTO_MIN_DIAS = 1
export const PERIODO_REENTRENAMIENTO_MAX_DIAS = 365

/** RF-18: ventana horaria de bajo impacto, formato "HH:MM-HH:MM" (24hs).
 * Replica `VENTANA_HORARIA_RE` de api/app/scoring/config_store.py. */
export const VENTANA_HORARIA_RE = /^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$/

export const NotifNivelesConfigSchema = z.object({
  bajo: z.boolean(),
  medio: z.boolean(),
  alto: z.boolean(),
  critico: z.boolean(),
})

export const NotificacionesConfigSchema = z.object({
  emails_admin: z.array(z.string()),
  notif_niveles: NotifNivelesConfigSchema,
})

export const HealthStatusSchema = z.object({
  status: z.enum(['healthy', 'degraded']),
  artefactos_cargados: z.boolean(),
  redis_ok: z.boolean(),
  redis_modo: z.enum(['real', 'fake']).optional(),
  postgres_configurado: z.boolean().optional(),
  postgres_ok: z.boolean().optional(),
  detalle: z.record(z.string(), z.boolean()),
})

export const AuditFormSchema = z.enum(['umbrales', 'acciones', 'reentrenamiento', 'notificaciones'])

export const AuditoriaEntryInSchema = z.object({
  form: AuditFormSchema,
  before: z.record(z.string(), z.unknown()).nullable().optional(),
  after: z.record(z.string(), z.unknown()),
  actor: z.string().nullable().optional(),
})

export const AuditoriaEntryOutSchema = z.object({
  form: AuditFormSchema,
  actor: z.string().nullable(),
  before: z.record(z.string(), z.unknown()).nullable(),
  after: z.record(z.string(), z.unknown()),
  timestamp: z.string(),
})

export const AuditoriaListOutSchema = z.object({
  items: z.array(AuditoriaEntryOutSchema),
  postgres_ok: z.boolean(),
})

export const ReentrenamientoLogEntryInSchema = z.object({
  fecha: z.string(),
  cantidad_eventos: z.number(),
  variacion_metrica: z.string(),
  actor: z.string().nullable().optional(),
})

export const ReentrenamientoLogEntryOutSchema = z.object({
  fecha: z.string(),
  cantidad_eventos: z.number(),
  variacion_metrica: z.string(),
  actor: z.string().nullable(),
  timestamp: z.string(),
})

export const ReentrenamientoLogListOutSchema = z.object({
  items: z.array(ReentrenamientoLogEntryOutSchema),
  postgres_ok: z.boolean(),
})

export const LoginOutSchema = z.object({
  role: z.enum(['admin', 'operador']),
  api_key: z.string().nullable(),
})
