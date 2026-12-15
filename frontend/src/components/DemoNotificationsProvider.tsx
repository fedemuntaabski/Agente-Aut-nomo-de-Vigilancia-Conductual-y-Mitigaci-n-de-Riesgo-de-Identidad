import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import DemoToast from './DemoToast'
import { DemoEventsContext } from '../lib/demoEventsContext'
import {
  DEMO_ROW_PULSE_ENABLED,
  DEMO_TOASTS_ENABLED,
  MAX_EVENTOS_RECIENTES,
  MAX_TOASTS_POR_TICK,
  PULSE_MS,
  TOAST_ENFORCEMENT_MS,
  TOAST_MS,
} from '../lib/demoNotifications'
import { notificar } from '../lib/desktopNotify'
import { cuerpoEvento, diffUsuarios, snapshotDe, tituloEvento } from '../lib/riskDiff'
import type { DemoEvent, Snapshot } from '../lib/riskDiff'
import { useNivelOrden } from '../hooks/useNivelOrden'
import type { UsuariosListOut } from '../types'

/**
 * Detecta cambios en el listado de usuarios y dispara los avisos de la demo
 * (toast, notificación de escritorio, pulso de fila).
 *
 * No hace fetch: se suscribe *pasivamente* al QueryCache de React Query, así que
 * observa lo que las páginas que ya pollean `/usuarios` traen cada 7s y no
 * agrega ni una sola llamada a la API. Consecuencia esperada: los avisos suenan
 * mientras esté abierta Usuarios o Alertas, que son las únicas que pollean esa
 * query.
 *
 * Todo el handler está envuelto en try/catch: si algo falla acá, el dashboard
 * sigue andando igual que sin esta capa.
 */
function DemoNotificationsProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()

  // Snapshot previo por queryHash: si en el futuro conviven varias paginaciones
  // de ['usuarios'], cada una se compara contra su propia foto.
  const snapshotsRef = useRef<Map<string, Snapshot>>(new Map())
  const timeoutsRef = useRef<Map<string, number>>(new Map())
  // RF-13: la suscripcion al QueryCache corre en un closure de useEffect que no
  // se re-crea por cada render — se lee el orden vigente via ref, mismo patron
  // que snapshotsRef/timeoutsRef.
  const nivelOrden = useNivelOrden()
  const nivelOrdenRef = useRef(nivelOrden)
  nivelOrdenRef.current = nivelOrden

  const [recentlyChanged, setRecentlyChanged] = useState<Set<string>>(() => new Set())
  const [recentEvents, setRecentEvents] = useState<DemoEvent[]>([])

  const marcarPulso = useCallback((uids: string[]) => {
    if (!DEMO_ROW_PULSE_ENABLED || uids.length === 0) return
    setRecentlyChanged((prev) => {
      const siguiente = new Set(prev)
      for (const uid of uids) siguiente.add(uid)
      return siguiente
    })
    for (const uid of uids) {
      const anterior = timeoutsRef.current.get(uid)
      if (anterior !== undefined) window.clearTimeout(anterior)
      const id = window.setTimeout(() => {
        timeoutsRef.current.delete(uid)
        setRecentlyChanged((prev) => {
          if (!prev.has(uid)) return prev
          const siguiente = new Set(prev)
          siguiente.delete(uid)
          return siguiente
        })
      }, PULSE_MS)
      timeoutsRef.current.set(uid, id)
    }
  }, [])

  useEffect(() => {
    const cache = queryClient.getQueryCache()
    const timeouts = timeoutsRef.current

    const unsubscribe = cache.subscribe((event) => {
      try {
        if (event.type !== 'updated') return
        const key = event.query.queryKey
        if (!Array.isArray(key) || key[0] !== 'usuarios') return

        const data = event.query.state.data as UsuariosListOut | undefined
        if (!data || !Array.isArray(data.items)) return

        const hash = event.query.queryHash
        const previo = snapshotsRef.current.get(hash) ?? new Map()
        const eventos = diffUsuarios(previo, data.items, nivelOrdenRef.current)
        // La foto se actualiza siempre, incluso sin eventos: el primer payload
        // solo siembra la baseline (diffUsuarios devuelve [] con prev vacío), así
        // que la carga inicial de la página nunca toastea.
        snapshotsRef.current.set(hash, snapshotDe(data.items))
        if (eventos.length === 0) return

        const visibles = eventos.slice(0, MAX_TOASTS_POR_TICK)
        const restantes = eventos.length - visibles.length

        for (const evento of visibles) {
          if (DEMO_TOASTS_ENABLED) {
            toast.custom(() => <DemoToast evento={evento} />, {
              duration: evento.enforcement ? TOAST_ENFORCEMENT_MS : TOAST_MS,
            })
          }
          // notificar() chequea su propio flag, el soporte del navegador y el
          // permiso; sin nada de eso, no-op silencioso.
          notificar(tituloEvento(evento), cuerpoEvento(evento), {
            tag: evento.uid,
            fuerte: evento.enforcement,
          })
        }

        if (restantes > 0 && DEMO_TOASTS_ENABLED) {
          toast.custom(
            () => (
              <div
                role="status"
                className="w-[22rem] max-w-[90vw] rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-secondary shadow-lg"
              >
                +{restantes} {restantes === 1 ? 'cambio más' : 'cambios más'} en este ciclo
              </div>
            ),
            { duration: TOAST_MS },
          )
        }

        marcarPulso(eventos.map((e) => e.uid))
        setRecentEvents((prev) => [...eventos, ...prev].slice(0, MAX_EVENTOS_RECIENTES))
      } catch {
        // Capa cosmética: nunca debe tumbar el dashboard.
      }
    })

    return () => {
      unsubscribe()
      for (const id of timeouts.values()) window.clearTimeout(id)
      timeouts.clear()
    }
  }, [queryClient, marcarPulso])

  const valor = useMemo(() => ({ recentlyChanged, recentEvents }), [recentlyChanged, recentEvents])

  return <DemoEventsContext.Provider value={valor}>{children}</DemoEventsContext.Provider>
}

export default DemoNotificationsProvider
