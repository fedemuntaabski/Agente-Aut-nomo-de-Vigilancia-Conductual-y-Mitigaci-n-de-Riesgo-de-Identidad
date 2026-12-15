import { useUmbrales } from './useUmbrales'
import { derivarNivelOrden, NIVEL_ORDEN_DEFAULT } from '../types/schemas'

/** RF-13: lista de nombres de nivel ordenada por limite inferior ascendente,
 * derivada de la config real de `umbrales` (reutiliza la cache de
 * `useUmbrales()` — sin fetch nuevo). Mientras la query esta pending/error,
 * devuelve el fallback de 4 niveles default para que ningun consumidor
 * necesite una rama de loading propia. */
export function useNivelOrden(): readonly string[] {
  const { data } = useUmbrales()
  if (!data) return NIVEL_ORDEN_DEFAULT
  return derivarNivelOrden(data)
}
