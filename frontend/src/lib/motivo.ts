import { nivelLabel } from './nivelDisplay'

/** Traduce a lenguaje llano las reglas de nivel que la API deja en `motivo`
 * (api/app/scoring/hybrid_service.py: regla de ubicacion, detector de exposicion,
 * puerta de linea base y novedad al nivel). Cada regla que no se reconoce
 * simplemente no aparece: el motivo completo se sigue mostrando en el detalle. */
export function reglasDelMotivo(motivo: string | null | undefined): string[] {
  if (!motivo) return []
  const reglas: string[] = []

  const ubicacion = motivo.match(/Nivel minimo (\w+) por ubicacion nueva \(([^)]*)\)/)
  if (ubicacion)
    reglas.push(
      `La regla de ubicación fijó el nivel mínimo en ${nivelLabel(ubicacion[1])}: el usuario apareció en un país ` +
        `que no usaba en los últimos 90 días (${ubicacion[2]}). El modelo no usa el país; esta regla lo evalúa aparte.`,
    )

  const exposicion = motivo.match(/Nivel minimo (\w+) por exposicion de contenido existente/)
  if (exposicion)
    reglas.push(
      `El detector de exposición fijó el nivel mínimo en ${nivelLabel(exposicion[1])}: contenido que ya existía ` +
        'se expuso hacia un destino externo que el usuario no usaba.',
    )

  if (/Nivel bajado a medio/.test(motivo))
    reglas.push(
      'La puerta de línea base bajó el nivel a Medio: el día no superó el volumen habitual de este usuario.',
    )

  const novedad = motivo.match(/Nivel elevado por primer acceso a ([^(]+?) \(novedad/)
  if (novedad)
    reglas.push(`La detección de novedad elevó el nivel por el primer acceso a ${novedad[1]}.`)

  return reglas
}
