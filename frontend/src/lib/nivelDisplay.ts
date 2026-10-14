import { AlertOctagon, AlertTriangle, Flame, ShieldAlert, ShieldCheck, Skull } from 'lucide-react'
import type { ComponentType } from 'react'

/** RF-13: consolida los ~9 mapas Record<nombre,X> duplicados (RiskBadge,
 * ThresholdRangeEditor, DemoToast, RecentActivityPanel, UserScoreCard,
 * NotificacionesForm, lib/riskDiff, UsersListPage, useDemoEvents) en un
 * unico lookup. Los nombres de nivel son arbitrarios (el admin los define
 * via PUT /config/umbrales), asi que color/icono se derivan de la POSICION
 * ordinal en la lista ordenada (0=primero/menor riesgo), no del nombre —
 * el label si usa el nombre crudo, con overrides para los 4 default. */

const LABEL_OVERRIDES: Record<string, string> = {
  bajo: 'Bajo',
  medio: 'Medio',
  alto: 'Alto',
  critico: 'Crítico',
}

export function nivelLabel(nivel: string | null): string {
  if (nivel === null) return 'Sin datos'
  return LABEL_OVERRIDES[nivel] ?? nivel.charAt(0).toUpperCase() + nivel.slice(1)
}

export function nivelIndex(nivel: string | null, nivelOrden: readonly string[]): number {
  if (nivel === null) return -1
  return nivelOrden.indexOf(nivel)
}

type NivelStyle = {
  className: string
  Icon: ComponentType<{ className?: string }> | null
}

const FALLBACK_STYLE: NivelStyle = {
  className: 'bg-surface-hover text-text-muted border-border',
  Icon: null,
}

/** Paleta por posicion ordinal (0-5). Las primeras 4 reutilizan las custom
 * properties --risk-low/medium/high/critical ya existentes; posicion 4 y 5
 * (5to y 6to nivel) usan --risk-fifth/--risk-sixth, agregadas en index.css
 * — colores PROPUESTOS, pendientes de aprobacion visual del autor. */
const STYLE_BY_POSITION: NivelStyle[] = [
  { className: 'bg-risk-low-bg text-risk-low-text border-risk-low-border', Icon: ShieldCheck },
  { className: 'bg-risk-medium-bg text-risk-medium-text border-risk-medium-border', Icon: ShieldAlert },
  { className: 'bg-risk-high-bg text-risk-high-text border-risk-high-border', Icon: AlertTriangle },
  {
    className:
      'bg-risk-critical-bg text-risk-critical-text border-risk-critical-border font-semibold ring-1 ring-risk-critical-border/50',
    Icon: AlertOctagon,
  },
  {
    className:
      'bg-risk-fifth-bg text-risk-fifth-text border-risk-fifth-border font-semibold ring-1 ring-risk-fifth-border/50',
    Icon: Flame,
  },
  {
    className:
      'bg-risk-sixth-bg text-risk-sixth-text border-risk-sixth-border font-semibold ring-1 ring-risk-sixth-border/50',
    Icon: Skull,
  },
]

export function nivelStyle(nivel: string | null, nivelOrden: readonly string[]): NivelStyle {
  const idx = nivelIndex(nivel, nivelOrden)
  if (idx < 0 || idx >= STYLE_BY_POSITION.length) return FALLBACK_STYLE
  return STYLE_BY_POSITION[idx]
}

/** Variante liviana para acentos de borde (ThresholdRangeEditor, UsersListPage). */
export function nivelAccentClassName(nivel: string | null, nivelOrden: readonly string[]): string {
  const idx = nivelIndex(nivel, nivelOrden)
  const borderClasses = [
    'border-l-2 border-l-risk-low-text',
    'border-l-2 border-l-risk-medium-text',
    'border-l-2 border-l-risk-high-text',
    'border-l-2 border-l-risk-critical-text',
    'border-l-2 border-l-risk-fifth-text',
    'border-l-2 border-l-risk-sixth-text',
  ]
  if (idx < 0 || idx >= borderClasses.length) return 'border-l-2 border-l-transparent'
  return borderClasses[idx]
}

/** Variante liviana solo-texto (UserScoreCard, RecentActivityPanel). */
export function nivelTextClassName(nivel: string | null, nivelOrden: readonly string[]): string {
  const idx = nivelIndex(nivel, nivelOrden)
  const textClasses = [
    'text-risk-low-text',
    'text-risk-medium-text',
    'text-risk-high-text',
    'text-risk-critical-text',
    'text-risk-fifth-text',
    'text-risk-sixth-text',
  ]
  if (idx < 0 || idx >= textClasses.length) return 'text-text'
  return textClasses[idx]
}

/** Acento de fila para listados (UsersListPage): solo colorea los 2 niveles
 * mas severos (ultimas 2 posiciones), igual que el ROW_ACCENT original de 4
 * niveles (critico/alto coloreados, medio/bajo transparentes) — evita ruido
 * visual en filas de bajo riesgo. Distinto de `nivelAccentClassName`, que
 * colorea las 6 posiciones (usado en el editor de umbrales, donde cada fila
 * debe diferenciarse). */
export function nivelRowAccentClassName(nivel: string | null, nivelOrden: readonly string[]): string {
  const idx = nivelIndex(nivel, nivelOrden)
  if (idx < 0 || idx < nivelOrden.length - 2) return 'border-l-2 border-l-transparent'
  return nivelAccentClassName(nivel, nivelOrden)
}

/** Peso de severidad para ordenar (menor = mas severo). `null`/nivel
 * desconocido cae al final. Reemplaza los NIVEL_PESO locales de
 * UsersListPage/AlertsPage. */
export function nivelPeso(nivel: string | null, nivelOrden: readonly string[]): number {
  const idx = nivelIndex(nivel, nivelOrden)
  if (idx < 0) return nivelOrden.length
  return nivelOrden.length - 1 - idx
}

const CSS_VAR_POSITION = ['low', 'medium', 'high', 'critical', 'fifth', 'sixth']

/** Variable CSS cruda del color de un nivel (para SVG/recharts, que no usan
 * clases Tailwind). Mismo criterio posicional que el resto del modulo. */
export function nivelCssVar(nivel: string | null, nivelOrden: readonly string[], kind: 'bg' | 'text' | 'border' | 'dot'): string {
  const idx = nivelIndex(nivel, nivelOrden)
  if (idx < 0 || idx >= CSS_VAR_POSITION.length) return kind === 'text' || kind === 'dot' ? 'var(--text-muted)' : 'transparent'
  return `var(--risk-${CSS_VAR_POSITION[idx]}-${kind})`
}

/** Franja de los umbrales vigentes en la que cae un score, o undefined. Solo
 * para redactar avisos (lo mismo que dibujan las franjas del grafico): el
 * nivel real lo decide la API con los umbrales vigentes al llegar cada evento. */
export function franjaDeScore(
  score: number | null,
  umbrales: Record<string, readonly [number, number]> | undefined,
): string | undefined {
  if (score === null || !umbrales) return undefined
  return Object.entries(umbrales).find(([, [lo, hi]]) => score >= lo && score < hi)?.[0]
}

/** Formato unico del score en todo el dashboard (1 decimal). */
export function formatScore(score: number): string {
  return score.toFixed(1)
}
