import type { FeatureContribucion } from '../types'

const FEATURE_LABEL: Record<string, string> = {
  n_events: 'Cantidad de eventos',
  n_distinct_types: 'Variedad de tipos de evento',
  n_distinct_countries: 'Países distintos',
  n_file_events: 'Eventos de archivos',
  n_login_events: 'Eventos de autenticación',
  avg_hour: 'Hora promedio',
  off_hours_ratio: 'Actividad fuera de horario',
  type_entropy: 'Diversidad de la actividad',
}

export function featureLabel(feature: string): string {
  return FEATURE_LABEL[feature] ?? feature
}

export const DIRECCION_TEXTO: Record<FeatureContribucion['direccion'], string> = {
  por_encima: 'por encima de lo habitual',
  por_debajo: 'por debajo de lo habitual',
}

/** Frases en lenguaje llano para el bloque "Por qué" (vista de explicacion).
 * Solo las 8 features IsoForest v1; una feature fuera de este diccionario
 * cae a `featureLabel` + DIRECCION_TEXTO, sin inventar frase. */
const FEATURE_FRASE: Record<string, Record<FeatureContribucion['direccion'], string>> = {
  n_events: {
    por_encima: 'Tuvo mucha más actividad de lo habitual',
    por_debajo: 'Tuvo mucha menos actividad de lo habitual',
  },
  n_distinct_types: {
    por_encima: 'Hizo más tipos de acciones distintas de lo habitual',
    por_debajo: 'Hizo menos tipos de acciones distintas de lo habitual',
  },
  n_distinct_countries: {
    por_encima: 'Se conectó desde más países de lo habitual',
    por_debajo: 'Se conectó desde menos países de lo habitual',
  },
  n_file_events: {
    por_encima: 'Trabajó con más archivos de lo habitual',
    por_debajo: 'Trabajó con menos archivos de lo habitual',
  },
  n_login_events: {
    por_encima: 'Inició sesión más veces de lo habitual',
    por_debajo: 'Inició sesión menos veces de lo habitual',
  },
  avg_hour: {
    por_encima: 'Trabajó más tarde en el día de lo habitual',
    por_debajo: 'Trabajó más temprano en el día de lo habitual',
  },
  off_hours_ratio: {
    por_encima: 'Tuvo más actividad fuera de horario de lo habitual',
    por_debajo: 'Tuvo menos actividad fuera de horario de lo habitual',
  },
  type_entropy: {
    por_encima: 'Su actividad fue más variada de lo habitual',
    por_debajo: 'Su actividad fue más repetitiva de lo habitual',
  },
}

/** La API agrega a la explicacion la novedad de recurso como "primer acceso a <tipo>:<recurso>"
 * (api/app/scoring/hybrid_service.py; tipos en novedad_service.py). No es una variable del modelo:
 * es un hecho ("uso algo por primera vez"), sin direccion ni intensidad de desvio. */
const PREFIJO_NOVEDAD = 'primer acceso a '

const RECURSO_TEXTO: Record<string, string> = {
  carpeta: 'la carpeta',
  carpeta_vigilada: 'la carpeta vigilada',
  destino: 'el destino de red',
  proceso: 'el programa',
  proceso_destino: 'la conexión',
}

/** Primera letra en minuscula, para insertar la frase dentro de una oracion sin tocar nombres propios. */
export function minusculaInicial(texto: string): string {
  return texto.charAt(0).toLowerCase() + texto.slice(1)
}

export function esNovedad(feature: string): boolean {
  return feature.startsWith(PREFIJO_NOVEDAD)
}

function novedadFrase(feature: string): string {
  const recurso = feature.slice(PREFIJO_NOVEDAD.length).replace(/ \(informativo\)$/, '')
  const sep = recurso.indexOf(':')
  const tipo = sep > 0 ? RECURSO_TEXTO[recurso.slice(0, sep)] : undefined
  return tipo ? `Usó por primera vez ${tipo} ${recurso.slice(sep + 1)}` : `Usó por primera vez ${recurso}`
}

export function featureFrase({ feature, direccion }: FeatureContribucion): string {
  if (esNovedad(feature)) return novedadFrase(feature)
  return FEATURE_FRASE[feature]?.[direccion] ?? `${featureLabel(feature)} ${DIRECCION_TEXTO[direccion]}`
}

/** Palabra para el tamaño del desvio, en vez de mostrar el z crudo. Cortes de
 * redaccion (no de negocio): arrancan en 1, el minimo que la API ya exige
 * para incluir una feature (Z_SCORE_MINIMO). */
export function intensidadDesvio(z: number): string {
  const a = Math.abs(z)
  if (a < 2) return 'Algo'
  if (a < 3) return 'Bastante'
  if (a < 5) return 'Muy'
  return 'Extremadamente'
}

/** Ancho relativo (0-1) de la barra de intensidad; satura en |z| = 6. */
export function intensidadPct(z: number): number {
  return Math.min(Math.abs(z) / 6, 1)
}

// Tipos que emite agent/collectors.py; uno desconocido se muestra tal cual.
const TIPO_EVENTO_LABEL: Record<string, string> = {
  file_created: 'creó un archivo',
  file_written: 'modificó un archivo',
  file_renamed: 'renombró un archivo',
  file_deleted: 'borró un archivo',
  app_enabled: 'abrió una aplicación',
  app_disabled: 'cerró una aplicación',
  login_successful: 'inició sesión',
  logout_occured: 'cerró sesión',
  public_share_accessed: 'accedió a un recurso compartido',
}

export function tipoEventoLabel(tipo: string): string {
  return TIPO_EVENTO_LABEL[tipo] ?? tipo
}

const ACCION_TEXTO: Record<string, string> = {
  alertar: 'solo generar una alerta',
  terminar_procesos: 'cerrar los procesos marcados',
  denegar_carpeta: 'bloquear el acceso a la carpeta protegida',
  terminar_y_denegar: 'cerrar los procesos marcados y bloquear el acceso a la carpeta protegida',
  suspender_proceso: 'pausar los procesos marcados',
}

export function accionTexto(accionId: string): string {
  return ACCION_TEXTO[accionId] ?? accionId
}

// Etiqueta corta (selector de /umbrales, tablas). La frase larga es accionTexto.
const ACCION_LABEL: Record<string, string> = {
  alertar: 'Alertar',
  terminar_procesos: 'Terminar procesos',
  denegar_carpeta: 'Denegar carpeta',
  terminar_y_denegar: 'Terminar y denegar',
  suspender_proceso: 'Suspender proceso',
  notificar_admin: 'Notificar admin',
}

export function accionLabel(accionId: string): string {
  return ACCION_LABEL[accionId] ?? accionId
}
