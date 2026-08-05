import { useCallback, useContext } from 'react'
import { DemoEventsContext } from '../lib/demoEventsContext'
import { DEMO_ROW_PULSE_ENABLED } from '../lib/demoNotifications'
import type { Nivel } from '../types'

/** Eventos recientes detectados por DemoNotificationsProvider (solo lectura). */
export function useDemoEvents() {
  return useContext(DemoEventsContext)
}

const CLASE_POR_NIVEL: Record<string, string> = {
  medio: 'demo-pulso demo-pulso-medio',
  alto: 'demo-pulso demo-pulso-alto',
  critico: 'demo-pulso demo-pulso-critico',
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

  return useCallback(
    (uid: string, nivel: Nivel) => {
      if (!DEMO_ROW_PULSE_ENABLED) return ''
      if (!recentlyChanged.has(uid)) return ''
      return nivel ? (CLASE_POR_NIVEL[nivel] ?? 'demo-pulso') : 'demo-pulso'
    },
    [recentlyChanged],
  )
}
