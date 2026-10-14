/** Formato único de fechas del dashboard: "28/8/2026, 14:32:39". Si el valor no
 * es una fecha válida se devuelve tal cual, para no mostrar "Invalid Date". */
export function formatFechaHora(valor: string | null | undefined): string {
  if (!valor) return '—'
  const d = new Date(valor)
  return Number.isNaN(d.getTime()) ? valor : d.toLocaleString('es-AR')
}

/** Fecha sin hora ("2026-08-28" → "28/8/2026"). Se arma a mano para que la zona
 * horaria local no corra el día. */
export function formatFecha(valor: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(valor)
  return m ? `${Number(m[3])}/${Number(m[2])}/${m[1]}` : valor
}

/** Solo la hora ("14:32:39"), para ejes y textos de una misma jornada. */
export function hora(valor: string): string {
  const d = new Date(valor)
  return Number.isNaN(d.getTime()) ? valor : d.toLocaleTimeString('es-AR', { hour12: false })
}
