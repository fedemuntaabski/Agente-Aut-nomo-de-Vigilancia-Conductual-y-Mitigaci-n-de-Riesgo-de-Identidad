import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Info, LineChart, Lightbulb, MessageSquareText, ShieldCheck } from 'lucide-react'
import { useUserScore } from '../hooks/useUserScore'
import { useUserEventosRecientes } from '../hooks/useUserEventosRecientes'
import { useUmbrales } from '../hooks/useUmbrales'
import {
  accionTexto,
  esNovedad,
  featureFrase,
  intensidadDesvio,
  intensidadPct,
  minusculaInicial,
  tipoEventoLabel,
} from '../lib/featureLabels'
import { reglasDelMotivo } from '../lib/motivo'
import { formatFechaHora, hora } from '../lib/formatFecha'
import { formatScore, franjaDeScore, nivelLabel } from '../lib/nivelDisplay'
import EventRiskTimeline from '../components/EventRiskTimeline'
import RiskBadge from '../components/RiskBadge'
import CoverageBadge from '../components/CoverageBadge'
import LearningProgressBadge from '../components/LearningProgressBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import type { Cobertura, EventoRecienteItem } from '../types'

// La explicacion (XAI) sale solo de IsolationForest; el LSTM no tiene.
const AVISO_COBERTURA: Record<Cobertura, string> = {
  completa:
    'El score combina dos modelos: uno mira el comportamiento del día y otro la secuencia de eventos. ' +
    'Esta explicación cubre solo el primero; el modelo de secuencias no ofrece explicación.',
  parcial: 'El score usa el modelo de comportamiento del día (Isolation Forest).',
  sin_score: 'Todavía no hay score para este usuario.',
}


/** "Bajo (12)": nivel en palabras con el puntaje como apoyo, no al reves. */
function NivelPuntaje({ nivel, score }: { nivel: string | null; score: number }) {
  return (
    <strong>
      {nivelLabel(nivel)} ({formatScore(score)})
    </strong>
  )
}

/** Lectura en una o dos frases de la linea de tiempo: inicio, estado actual y
 * la mayor suba. Solo redacta lo que ya trae `eventos-recientes`. */
function LecturaEvolucion({ eventos }: { eventos: EventoRecienteItem[] }) {
  // La API devuelve el mas reciente primero.
  const pts = [...eventos].reverse().filter((e) => e.risk_score_hibrido !== null) as Array<
    EventoRecienteItem & { risk_score_hibrido: number }
  >
  if (pts.length < 2) return null
  const primero = pts[0]
  const ultimo = pts[pts.length - 1]
  let suba = 0
  let subaEn: (typeof pts)[number] | null = null
  for (let i = 1; i < pts.length; i++) {
    const d = pts[i].risk_score_hibrido - pts[i - 1].risk_score_hibrido
    if (d > suba) {
      suba = d
      subaEn = pts[i]
    }
  }
  const pico = pts.reduce((a, b) => (b.risk_score_hibrido > a.risk_score_hibrido ? b : a))

  return (
    <p className="mb-3 text-sm text-text">
      Al principio de este tramo estaba en <NivelPuntaje nivel={primero.nivel_sugerido} score={primero.risk_score_hibrido} />{' '}
      ({hora(primero.timestamp)}) y ahora está en <NivelPuntaje nivel={ultimo.nivel_sugerido} score={ultimo.risk_score_hibrido} />{' '}
      ({hora(ultimo.timestamp)}).
      {subaEn && suba >= 5 && (
        <>
          {' '}La mayor suba fue de <strong>{formatScore(suba)} puntos</strong> cuando el usuario{' '}
          <em>{tipoEventoLabel(subaEn.tipo)}</em> ({hora(subaEn.timestamp)}).
        </>
      )}
      {pico.risk_score_hibrido - ultimo.risk_score_hibrido >= 5 && (
        <>
          {' '}El punto más alto fue <NivelPuntaje nivel={pico.nivel_sugerido} score={pico.risk_score_hibrido} /> a las{' '}
          {hora(pico.timestamp)}.
        </>
      )}
    </p>
  )
}

function UserExplanationPage() {
  const { uid = '' } = useParams<{ uid: string }>()
  const { data, isPending, isError, error, refetch } = useUserScore(uid)
  const eventos = useUserEventosRecientes(uid)
  const umbrales = useUmbrales()

  if (isPending) return <LoadingState label="Cargando score..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  const items = eventos.data?.items ?? []
  const explicacionTotal = data.explicacion ?? []
  // Las señales del modelo tienen dirección e intensidad; la novedad de recurso es un hecho de contexto.
  const explicacion = explicacionTotal.filter((c) => !esNovedad(c.feature))
  const novedades = explicacionTotal.filter((c) => esNovedad(c.feature))
  const reglas = reglasDelMotivo(data.motivo)
  const score = data.risk_score_hibrido
  const limiteNivel = data.nivel_sugerido ? umbrales.data?.[data.nivel_sugerido]?.[0] : undefined
  const franjaHoy = franjaDeScore(score, umbrales.data)
  const nivelDesfasado = franjaHoy !== undefined && franjaHoy !== data.nivel_sugerido
  const ultimoEvento = items[0]?.timestamp  // accion_sugerida es texto descriptivo del nivel (no un id); fallback si no hay accion_id.
  const accionId = data.accion_id ?? data.accion_sugerida

  return (
    <div>
      <Link
        to={`/usuarios/${encodeURIComponent(uid)}`}
        className="inline-flex items-center gap-1 text-sm text-text-secondary hover:text-brand hover:underline"
      >
        <ArrowLeft className="h-4 w-4" />
        Volver al detalle
      </Link>
      <h1 className="page-title mb-1 mt-2 text-text">Por qué pasó esto</h1>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm text-text">{data.uid}</span>
        <RiskBadge nivel={data.nivel_sugerido} />
        <CoverageBadge cobertura={data.cobertura} />
        <LearningProgressBadge
          enAprendizaje={data.en_aprendizaje}
          totalEvents={data.total_events}
          umbral={data.umbral_aprendizaje}
        />
      </div>

      <Card>
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <MessageSquareText className="h-4 w-4 text-text-secondary" />
          En resumen
        </h2>
        {data.cobertura === 'sin_score' || score === null ? (
          <p className="text-sm text-text">Todavía no hay datos suficientes para calcular un riesgo.</p>
        ) : (
          <div className="space-y-2 text-sm leading-relaxed text-text">
            <p>
              Este usuario está en nivel <strong>{nivelLabel(data.nivel_sugerido)}</strong>: su puntaje de riesgo es{' '}
              <strong>{formatScore(score)} de 100</strong>
              {limiteNivel !== undefined && (
                <>
                  {' '}y ese nivel empieza en <strong>{limiteNivel}</strong>
                </>
              )}
              .
            </p>
            {nivelDesfasado && (
              <p>
                Con los umbrales vigentes, un puntaje de {formatScore(score)} cae en la franja{' '}
                <strong>{nivelLabel(franjaHoy)}</strong>. El nivel <strong>{nivelLabel(data.nivel_sugerido)}</strong> lo
                decidió la API al llegar el último evento
                {ultimoEvento ? ` (${formatFechaHora(ultimoEvento)})` : ''}, por una regla de nivel o con la
                configuración de umbrales de ese momento. Se recalcula con el próximo evento.
              </p>
            )}
            {data.regla_piso_aplicada && (
              <p>
                El modelo marcó el día como anómalo por su cuenta. Cuando eso pasa (regla de piso), el sistema nunca
                deja el nivel por debajo de <strong>alto</strong>, aunque el puntaje sea menor.
              </p>
            )}
            {reglas.map((regla) => (
              <p key={regla}>{regla}</p>
            ))}
            {explicacion.length > 0 && (
              <p>
                Lo que más pesó:{' '}
                {explicacion.map((c, i) => (
                  <span key={c.feature}>
                    {i > 0 && (i === explicacion.length - 1 ? ' y ' : '; ')}
                    <strong>{minusculaInicial(featureFrase(c))}</strong> ({intensidadDesvio(c.z_score).toLowerCase()} fuera
                    de lo típico)
                  </span>
                ))}
                .
              </p>
            )}
            {novedades.length > 0 && (
              <p>
                Como contexto (no cambia el puntaje): {novedades.map((c) => minusculaInicial(featureFrase(c))).join('; ')}.
              </p>
            )}
            <p>
              Por eso el sistema le indicó al agente: <strong>{accionTexto(accionId)}</strong>.
            </p>
            {data.en_aprendizaje && (
              <p>
                Todavía está aprendiendo cómo se comporta este usuario ({data.total_events} de{' '}
                {data.umbral_aprendizaje} eventos). Mientras tanto la acción se suaviza a solo alertar, salvo en
                archivos sensibles.
              </p>
            )}
          </div>
        )}
      </Card>

      <Card className="mt-6">
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <LineChart className="h-4 w-4 text-text-secondary" />
          Cómo evolucionó el riesgo
        </h2>
        <LecturaEvolucion eventos={items} />
        <p className="mb-3 text-xs text-text-muted">
          Últimos {items.length} eventos evaluados (la API guarda una cantidad acotada, configurable). Las franjas de
          color son los niveles de riesgo vigentes; pasá el mouse sobre un punto para ver qué hizo el usuario.
        </p>
        {eventos.isError ? (
          <ErrorState message={(eventos.error as Error).message} onRetry={eventos.refetch} />
        ) : items.length > 0 ? (
          <EventRiskTimeline eventos={items} umbrales={umbrales.data} />
        ) : (
          <p className="text-sm text-text-muted">{eventos.isPending ? 'Cargando...' : 'Sin eventos registrados.'}</p>
        )}
      </Card>

      <Card className="mt-6">
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <Lightbulb className="h-4 w-4 text-text-secondary" />
          Señales que se desviaron
        </h2>
        {explicacion.length > 0 ? (
          <ul className="space-y-3">
            {explicacion.map((c) => (
              <li key={c.feature} title={`z = ${c.z_score.toFixed(1)}`}>
                <p className="text-sm font-medium text-text">{featureFrase(c)}</p>
                <div className="mt-1 flex items-center gap-2">
                  <div className="h-2 w-40 overflow-hidden rounded-full bg-surface-hover">
                    <div className="h-full rounded-full bg-brand" style={{ width: `${intensidadPct(c.z_score) * 100}%` }} />
                  </div>
                  <span className="text-xs text-text-secondary">{intensidadDesvio(c.z_score)} fuera de lo típico</span>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-text-secondary">
            Ningún indicador se desvió lo suficiente del comportamiento típico en el último evento.
          </p>
        )}
        {novedades.length > 0 && (
          <div className="mt-3">
            <p className="text-xs font-medium uppercase tracking-wide text-text-muted">Recursos usados por primera vez</p>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-text">
              {novedades.map((c) => (
                <li key={c.feature}>{featureFrase(c)}</li>
              ))}
            </ul>
            <p className="mt-1 text-xs text-text-muted">Dato de contexto para el analista: no suma al puntaje.</p>
          </div>
        )}
        <p className="mt-3 text-xs text-text-muted">
          Explicación del último evento. Compara con el comportamiento típico aprendido por el modelo, no con el
          historial propio de este usuario.
        </p>
        <p className="mt-3 flex items-start gap-1.5 rounded-md border border-border bg-surface-hover px-3 py-2 text-xs text-text-secondary">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          {AVISO_COBERTURA[data.cobertura]}
        </p>
      </Card>

      <Card className="mt-6">
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <ShieldCheck className="h-4 w-4 text-text-secondary" />
          Acción
        </h2>
        <p className="text-sm text-text">
          El sistema (PDP) le indicó al agente: <strong>{accionTexto(accionId)}</strong>{' '}
          {data.accion_id && <span className="font-mono text-xs text-text-muted">({data.accion_id})</span>}
        </p>
        {data.last_confirmacion_accion_id && (
          <p className="mt-2 text-xs text-text-muted">
            Último resultado informado por el agente (no verificado por la API): {data.last_confirmacion_accion_id} —{' '}
            {data.last_confirmacion_estado ?? '—'}
            {data.last_confirmacion_timestamp ? ` (${formatFechaHora(data.last_confirmacion_timestamp)})` : ''}
          </p>
        )}
      </Card>
    </div>
  )
}

export default UserExplanationPage
