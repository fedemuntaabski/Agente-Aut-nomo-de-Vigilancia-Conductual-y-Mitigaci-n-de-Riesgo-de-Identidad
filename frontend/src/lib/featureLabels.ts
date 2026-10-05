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
