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

export function featureFrase({ feature, direccion }: FeatureContribucion): string {
  return FEATURE_FRASE[feature]?.[direccion] ?? `${featureLabel(feature)} ${DIRECCION_TEXTO[direccion]}`
}
