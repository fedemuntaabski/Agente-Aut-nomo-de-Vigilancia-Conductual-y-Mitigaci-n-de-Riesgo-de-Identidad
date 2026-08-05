import { createContext } from 'react'
import type { DemoEvent } from './riskDiff'

export type DemoEventsValue = {
  /** uids que se actualizaron hace menos de PULSE_MS (para el pulso de fila). */
  recentlyChanged: Set<string>
  /** Últimos eventos detectados, más nuevo primero. */
  recentEvents: DemoEvent[]
}

/**
 * El default vacío es intencional: si el provider se saca del árbol, los
 * consumidores siguen funcionando (sin pulso, sin panel) en vez de romper.
 */
export const DemoEventsContext = createContext<DemoEventsValue>({
  recentlyChanged: new Set<string>(),
  recentEvents: [],
})
