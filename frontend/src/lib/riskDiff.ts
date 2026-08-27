// Diff puro entre dos fotos del listado de usuarios. Sin React, sin efectos:
// recibe el snapshot previo y los items actuales, devuelve qué vale la pena
// avisar. Toda la política de "qué es un evento" vive acá.

import { ACCIONES_FUERTES, SCORE_DELTA_MIN } from './demoNotifications'
import { nivelIndex, nivelLabel, nivelPeso } from './nivelDisplay'
import type { Nivel, UsuarioResumen } from '../types'

export type MotivoEvento = 'nuevo' | 'nivel' | 'score'

export type DemoEvent = {
  uid: string
  nivel: Nivel
  nivelPrevio: Nivel
  score: number | null
  /** Acción decidida por la API (accion_sugerida), no ejecución confirmada en el host. */
  accion: string | null
  motivo: MotivoEvento
  enforcement: boolean
  ts: number
}

export type EstadoUsuario = {
  nivel: Nivel
  score: number | null
  accion: string | null
}

export type Snapshot = Map<string, EstadoUsuario>

/** Niveles que ameritan aviso: el primero de la lista ordenada (`bajo` por
 * default) y `null` son ruido para la demo. RF-13: se decide por posicion
 * ordinal (no primero), asi que un nivel 5to/6to custom queda cubierto
 * automaticamente sin agregar su nombre a una lista fija. */
function esRelevante(nivel: Nivel, nivelOrden: readonly string[]): boolean {
  return nivelIndex(nivel, nivelOrden) > 0
}

export function esAccionFuerte(accion: string | null): boolean {
  return accion !== null && ACCIONES_FUERTES.includes(accion)
}

export function snapshotDe(items: UsuarioResumen[]): Snapshot {
  const snap: Snapshot = new Map()
  for (const u of items) {
    snap.set(u.uid, {
      nivel: u.nivel_sugerido,
      score: u.risk_score_hibrido,
      accion: u.accion_sugerida,
    })
  }
  return snap
}

/**
 * Compara `prev` contra `items` y devuelve los eventos que merecen aviso,
 * ordenados por severidad.
 *
 * Reglas:
 *  - uid que no estaba en `prev`  → evento si su nivel no es el mas bajo.
 *  - cambio de `nivel_sugerido`   → evento siempre (incluida la baja de nivel).
 *  - mismo nivel, |Δ score| >= SCORE_DELTA_MIN → evento solo si el nivel actual
 *    no es el mas bajo (evita ruido de usuarios en el primer nivel).
 *
 * Con `prev` vacío devuelve [] — el primer payload solo siembra la baseline y
 * nunca toastea la carga inicial de la página. `nivelOrden` (RF-13) es la
 * lista de niveles ordenada por limite inferior, la misma que usa el resto
 * del dashboard — ver hooks/useNivelOrden.ts.
 */
export function diffUsuarios(prev: Snapshot, items: UsuarioResumen[], nivelOrden: readonly string[]): DemoEvent[] {
  if (prev.size === 0) return []

  const ts = Date.now()
  const eventos: DemoEvent[] = []

  for (const u of items) {
    const antes = prev.get(u.uid)
    const nivel = u.nivel_sugerido
    const score = u.risk_score_hibrido
    const relevante = esRelevante(nivel, nivelOrden)

    let motivo: MotivoEvento | null = null

    if (!antes) {
      if (relevante) motivo = 'nuevo'
    } else if (antes.nivel !== nivel) {
      motivo = 'nivel'
    } else if (
      relevante &&
      antes.score !== null &&
      score !== null &&
      Math.abs(score - antes.score) >= SCORE_DELTA_MIN
    ) {
      motivo = 'score'
    }

    if (!motivo) continue

    eventos.push({
      uid: u.uid,
      nivel,
      nivelPrevio: antes ? antes.nivel : null,
      score,
      accion: u.accion_sugerida,
      motivo,
      enforcement: esAccionFuerte(u.accion_sugerida),
      ts,
    })
  }

  // Más severo primero: si hay ráfaga y se recorta, sobrevive lo importante.
  return eventos.sort((a, b) => {
    if (a.enforcement !== b.enforcement) return a.enforcement ? -1 : 1
    return nivelPeso(a.nivel, nivelOrden) - nivelPeso(b.nivel, nivelOrden)
  })
}

// --- Texto del evento -------------------------------------------------------
// Compartido por el toast de sonner y la notificación de escritorio para que
// digan exactamente lo mismo.

export function labelNivel(nivel: Nivel): string {
  return nivelLabel(nivel)
}

export function textoScore(score: number | null): string {
  return score === null ? 'sin score' : `score ${score.toFixed(1)}`
}

/**
 * Título del aviso.
 *
 * Ojo con la redacción de enforcement: `/usuarios` devuelve `accion_sugerida`,
 * o sea la acción que la API decidió — el dashboard no recibe confirmación de
 * que el agente la haya ejecutado en el host. Por eso dice "Acción de
 * enforcement" y no "Acción ejecutada".
 */
export function tituloEvento(e: DemoEvent): string {
  if (e.enforcement) return `⚠ Acción de enforcement: ${e.accion} sobre ${e.uid}`
  if (e.motivo === 'nivel') return `${e.uid} → ${labelNivel(e.nivel)}`
  if (e.motivo === 'nuevo') return `${e.uid} · nuevo en ${labelNivel(e.nivel)}`
  return `${e.uid} · ${labelNivel(e.nivel)}`
}

export function cuerpoEvento(e: DemoEvent): string {
  const partes: string[] = []
  if (e.motivo === 'nivel' && e.nivelPrevio !== e.nivel) {
    partes.push(`${labelNivel(e.nivelPrevio)} → ${labelNivel(e.nivel)}`)
  } else {
    partes.push(`Nivel ${labelNivel(e.nivel)}`)
  }
  partes.push(textoScore(e.score))
  if (e.accion) partes.push(`acción ${e.accion}`)
  return partes.join(' · ')
}
