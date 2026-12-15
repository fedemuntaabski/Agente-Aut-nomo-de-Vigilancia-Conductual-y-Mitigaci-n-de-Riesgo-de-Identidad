import { useCallback, useContext } from 'react'
import { DemoEventsContext } from '../lib/demoEventsContext'
import { DEMO_ROW_PULSE_ENABLED } from '../lib/demoNotifications'
import { nivelIndex } from '../lib/nivelDisplay'
import { useNivelOrden } from './useNivelOrden'
import type { Nivel } from '../types'

/** Eventos recientes detectados por DemoNotificationsProvider (solo lectura). */
export function useDemoEvents() {
  return useContext(DemoEventsContext)
}

/** RF-13: color del pulso por posicion ordinal (bajo/posicion 0 nunca pulsa —
 * "niveles ruidosos"). Solo hay 3 variantes CSS (medio/alto/critico,
 * index.css); posicion 3+ (incluye 5to/6to nivel custom) reutiliza el pulso
 * "critico" — no se agregaron variantes de color propias para no inflar la
 * capa de demo por un flourish visual menor. */
function clasePulsoPorPosicion(idx: number): string {
  if (idx <= 0) return ''
  if (idx === 1) return 'demo-pulso demo-pulso-medio'
  if (idx === 2) return 'demo-pulso demo-pulso-alto'
  return 'demo-pulso demo-pulso-critico'
}

/**
 * Devuelve una función `(uid, nivel) => clase`. Se llama una sola vez por
 * componente (no dentro del .map de las filas, que violaría las reglas de
 * hooks) y la función resultante se usa por fila.
 *
 * La clase se concatena al className existente de la fila: no reemplaza nada.
 * Con DEMO_ROW_PULSE_ENABLED en false devuelve siempre ''.
 */
export function useRowPulse(): (uid: string, nivel: Nivel) => string {
  const { recentlyChanged } = useContext(DemoEventsContext)
  const nivelOrden = useNivelOrden()

  return useCallback(
    (uid: string, nivel: Nivel) => {
      if (!DEMO_ROW_PULSE_ENABLED) return ''
      if (!recentlyChanged.has(uid)) return ''
      const idx = nivelIndex(nivel, nivelOrden)
      return idx < 0 ? 'demo-pulso' : clasePulsoPorPosicion(idx)
    },
    [recentlyChanged, nivelOrden],
  )
}
