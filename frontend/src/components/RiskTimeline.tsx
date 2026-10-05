import { LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer } from 'recharts'
import { formatFecha } from '../lib/formatFecha'

export type RiskTimelinePoint = { fecha: string; risk_score_hibrido: number }

function RiskTimeline({ data }: { data: RiskTimelinePoint[] }) {
  return (
    <div className="h-48 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data}>
          <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
          <XAxis
            dataKey="fecha"
            tickFormatter={formatFecha}
            tick={{ fontSize: 12, fill: 'var(--color-text-secondary)' }}
            stroke="var(--color-border-strong)"
          />
          <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: 'var(--color-text-secondary)' }} stroke="var(--color-border-strong)" />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 6,
              fontSize: 12,
              color: 'var(--color-text)',
            }}
            labelFormatter={(label) => formatFecha(String(label))}
            labelStyle={{ color: 'var(--color-text-secondary)' }}
          />
          <Line
            type="monotone"
            dataKey="risk_score_hibrido"
            stroke="var(--color-brand)"
            strokeWidth={2.5}
            dot={{ r: 3, fill: 'var(--color-brand)' }}
            activeDot={{ r: 5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export default RiskTimeline
