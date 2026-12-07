import { z } from 'zod'
import { nivelLabel } from '../lib/nivelDisplay'

/** RF-13: cantidad de niveles configurable (3-6), nombres arbitrarios definidos
 * por el admin via PUT /config/umbrales. Sin enum fijo, mismo criterio de
 * genericidad que el backend (`str | None`, sin Literal). */
export const NivelSchema = z.string().nullable()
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
  accion_id: z.string().nullable(),
  explicacion: z.array(FeatureContribucionSchema).nullable().optional(),
  en_aprendizaje: z.boolean(),
  total_events: z.number(),
  umbral_aprendizaje: z.number(),
  w_iso_efectivo: z.number().nullable().optional(),
  regla_piso_aplicada: z.boolean().nullable().optional(),
  personal_baseline_n: z.number().nullable().optional(),
  motivo: z.string().nullable().optional(),
  cola_clases: z.array(z.string()).optional(),
  en_cola: z.boolean().optional(),
  role: z.string().nullable().optional(),
  department: z.string().nullable().optional(),
  iam_nivel: z.string().nullable().optional(),
  iam_sesiones_revocadas: z.boolean().nullable().optional(),
  last_confirmacion_accion_id: z.string().nullable().optional(),
  last_confirmacion_estado: z.string().nullable().optional(),
  last_confirmacion_timestamp: z.string().nullable().optional(),
  last_confirmacion_detalle: z.array(z.string()).nullable().optional(),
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
  segundos_sin_eventos: z.number().nullable().optional(),
  sin_reportar: z.boolean().optional(),
  cola_clases: z.array(z.string()).optional(),
  en_cola: z.boolean().optional(),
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
  explicacion: z.array(FeatureContribucionSchema).nullable().optional(),
})

export const EventosRecientesOutSchema = z.object({
  uid: z.string(),
  items: z.array(EventoRecienteItemSchema),
})

const RangoSchema = z.tuple([z.number(), z.number()])

/** RF-13: fallback estatico de 4 niveles, usado solo mientras `useUmbrales()`
 * esta pending/error (ver hooks/useNivelOrden.ts) — la fuente de verdad real
 * es la config vigente en el backend, no este array. */
export const NIVEL_ORDEN_DEFAULT = ['bajo', 'medio', 'alto', 'critico'] as const

/** Ordena los nombres de nivel de un `UmbralesConfig` por limite inferior
 * ascendente — mismo criterio que `_validate_umbrales` en
 * api/app/scoring/config_store.py. Es la unica fuente real de "orden de
 * niveles" del lado del cliente. */
export function derivarNivelOrden(umbrales: Record<string, readonly [number, number]>): string[] {
  return Object.entries(umbrales)
    .sort(([, [lowA]], [, [lowB]]) => lowA - lowB)
    .map(([nivel]) => nivel)
}

export const UmbralesConfigSchema = z.record(z.string(), RangoSchema).refine(
  (data) => {
    const n = Object.keys(data).length
    return n >= 3 && n <= 6
  },
  { message: 'Debe haber entre 3 y 6 niveles de riesgo.' },
)

/** Replica las reglas de `_validate_umbrales` (api/app/scoring/config_store.py)
 * para dar feedback en el cliente antes de golpear la API, que sigue siendo
 * la fuente de verdad de la validación. El orden se deriva ordenando por
 * limite inferior, no por una lista de nombres fija. */
export const UmbralesConfigWithRulesSchema = UmbralesConfigSchema.superRefine((data, ctx) => {
  const nivelOrden = derivarNivelOrden(data)
  const ordered = nivelOrden.map((nivel) => data[nivel])

  if (ordered[0][0] !== 0) {
    ctx.addIssue({ code: 'custom', message: 'El primer nivel debe empezar en 0.' })
  }
  ordered.forEach(([low, high], i) => {
    if (low >= high) {
      ctx.addIssue({ code: 'custom', message: `Rango inválido en ${nivelLabel(nivelOrden[i])}: desde ${low} hasta ${high}.` })
    }
  })
  for (let i = 0; i < ordered.length - 1; i++) {
    const [, high] = ordered[i]
    const [nextLow] = ordered[i + 1]
    if (high !== nextLow) {
      ctx.addIssue({
        code: 'custom',
        message: `Los rangos deben ser contiguos, sin huecos ni solapes: ${nivelLabel(nivelOrden[i])} termina en ${high} pero ${nivelLabel(nivelOrden[i + 1])} empieza en ${nextLow}.`,
      })
    }
  }
  const [, ultimoHigh] = ordered[ordered.length - 1]
  if (ultimoHigh < 100) {
    ctx.addIssue({ code: 'custom', message: 'El último nivel debe llegar hasta 100 o más.' })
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

export const AccionesConfigSchema = z.record(z.string(), AccionIdSchema).refine(
  (data) => {
    const n = Object.keys(data).length
    return n >= 3 && n <= 6
  },
  { message: 'Debe haber entre 3 y 6 niveles con acción asignada.' },
)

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

export const AprendizajeConfigSchema = z.object({
  umbral_usuario_nuevo_total_events: z.number(),
})

export const UMBRAL_APRENDIZAJE_MIN = 1
export const UMBRAL_APRENDIZAJE_MAX = 1000

export const IAMProveedorSchema = z.object({
  nombre: z.string(),
  tipo: z.enum(['keycloak', 'entra']),
  base_url: z.string(),
  realm: z.string(),
  client_id: z.string(),
  secret_env: z.string(),
  tenant: z.string().default(''),
  secret_definido: z.boolean().optional(),
})

export const IAMConfigSchema = z.object({
  proveedores: z.array(IAMProveedorSchema),
  origen: z.enum(['redis', 'entorno']),
  iam_provider_env: z.string(),
})

export const IAMProbarOutSchema = z.object({
  resultados: z.array(
    z.object({ proveedor: z.string(), ok: z.boolean(), ms: z.number(), error: z.string().nullable() }),
  ),
})

export const NotifNivelesConfigSchema = z.record(z.string(), z.boolean())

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

// cuentas_servicio: se edita solo por API (PUT /config/cuentas_servicio); aca solo se muestra en la auditoria
export const AuditFormSchema = z.enum([
  'umbrales',
  'acciones',
  'reentrenamiento',
  'notificaciones',
  'aprendizaje',
  'iam',
  'cuentas_servicio',
])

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
