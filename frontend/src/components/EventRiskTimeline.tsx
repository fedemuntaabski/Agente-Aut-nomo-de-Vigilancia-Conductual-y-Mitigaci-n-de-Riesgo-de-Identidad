import { ComposedChart, Line, XAxis, YAxis, Tooltip, ReferenceArea, ResponsiveContainer } from 'recharts'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { formatScore, nivelCssVar, nivelLabel } from '../lib/nivelDisplay'
import { formatFechaHora, hora } from '../lib/formatFecha'
import { tipoEventoLabel } from '../lib/featureLabels'
import type { EventoRecienteItem, UmbralesConfig } from '../types'

type Punto = EventoRecienteItem & { idx: number }

// Toda accion distinta de la minima ("alertar") se marca con rombo.
function tieneAccionFuerte(accion: string | null): boolean {
  return accion !== null && accion !== 'alertar'
}

type DotProps = { cx?: number; cy?: number; payload?: Punto }

function EventoDot({ cx, cy, payload, nivelOrden }: DotProps & { nivelOrden: readonly string[] }) {
  if (cx === undefined || cy === undefined || !payload || payload.risk_score_hibrido === null) return null
  const fill = nivelCssVar(payload.nivel_sugerido, nivelOrden, 'dot')
  if (tieneAccionFuerte(payload.accion_id)) {
    const r = 7
    return (
      <polygon
        points={`${cx},${cy - r} ${cx + r},${cy} ${cx},${cy + r} ${cx - r},${cy}`}
        fill={fill}
        stroke="var(--text)"
        strokeWidth={1.5}
      />
    )
  }
  return <circle cx={cx} cy={cy} r={4} fill={fill} stroke="var(--surface)" strokeWidth={1} />
}

function EventoTooltip({ active, payload, nivelOrden }: {
  active?: boolean
  payload?: ReadonlyArray<{ payload: Punto }>
  nivelOrden: readonly string[]
}) {
  if (!active || !payload?.length) return null
  const e = payload[0].payload
  return (
    <div className="rounded-md border border-border bg-surface px-3 py-2 text-xs text-text shadow-card-md">
      <p className="text-text-secondary">{formatFechaHora(e.timestamp)}</p>
      <p>
        Score: <span className="font-mono">{e.risk_score_hibrido !== null ? formatScore(e.risk_score_hibrido) : '—'}</span>
      </p>
      <p>
        Nivel:{' '}
        <span style={{ color: nivelCssVar(e.nivel_sugerido, nivelOrden, 'text') }}>{nivelLabel(e.nivel_sugerido)}</span>
      </p>
      <p>Evento: {tipoEventoLabel(e.tipo)}</p>
      <p>Acción sugerida por el PDP: {e.accion_id ?? '—'}</p>
    </div>
  )
}

/** Score por evento sobre bandas de fondo por nivel. Las bandas salen de los
 * umbrales vigentes (3 a 6 niveles, RF-13), nunca de una lista fija. */
function EventRiskTimeline({ eventos, umbrales }: { eventos: EventoRecienteItem[]; umbrales: UmbralesConfig | undefined }) {
  const nivelOrden = useNivelOrden()
  // La API devuelve el mas reciente primero; el grafico se lee cronologicamente.
  const data: Punto[] = [...eventos].reverse().map((e, idx) => ({ ...e, idx }))

  return (
    <div>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 56, bottom: 0, left: -16 }}>
            {nivelOrden.map((nivel) => {
              const rango = umbrales?.[nivel]
              if (!rango) return null
              return (
                <ReferenceArea
                  key={nivel}
                  y1={rango[0]}
                  // El ultimo nivel termina en 100.0001 (cierre del rango); el eje va hasta 100.
                  y2={Math.min(rango[1], 100)}
                  fill={nivelCssVar(nivel, nivelOrden, 'bg')}
                  fillOpacity={1}
                  // Borde por franja: en oscuro medio (ambar) y alto (naranja)
                  // tienen rellenos casi iguales; el borde marca el corte.
                  stroke={nivelCssVar(nivel, nivelOrden, 'border')}
                  strokeWidth={1}
                  ifOverflow="hidden"
                  label={{
                    value: nivelLabel(nivel),
                    position: 'right',
                    fontSize: 11,
                    fill: nivelCssVar(nivel, nivelOrden, 'text'),
                  }}
                />
              )
            })}
            <XAxis
              dataKey="idx"
              tickFormatter={(i: number) => (data[i] ? hora(data[i].timestamp) : '')}
              tick={{ fontSize: 11, fill: 'var(--text-secondary)' }}
              stroke="var(--border-strong)"
              minTickGap={24}
            />
            <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tick={{ fontSize: 11, fill: 'var(--text-secondary)' }} stroke="var(--border-strong)" />
            <Tooltip content={<EventoTooltip nivelOrden={nivelOrden} />} />
            <Line
              type="linear"
              dataKey="risk_score_hibrido"
              stroke="var(--text-secondary)"
              strokeWidth={1.5}
              connectNulls={false}
              isAnimationActive={false}
              dot={(props) => (
                <EventoDot key={props.index} cx={props.cx} cy={props.cy} payload={props.payload as Punto} nivelOrden={nivelOrden} />
              )}
              activeDot={{ r: 5 }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 flex flex-wrap items-center gap-4 text-xs text-text-muted">
        <span className="inline-flex items-center gap-1.5">
          <svg width="10" height="10" aria-hidden="true">
            <circle cx="5" cy="5" r="4" fill="var(--text-secondary)" />
          </svg>
          Evento evaluado
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="14" height="14" aria-hidden="true">
            <polygon points="7,1 13,7 7,13 1,7" fill="var(--text-secondary)" stroke="var(--text)" strokeWidth="1.5" />
          </svg>
          Acción sugerida por el PDP distinta de “alertar”
        </span>
      </p>
    </div>
  )
}

export default EventRiskTimeline
