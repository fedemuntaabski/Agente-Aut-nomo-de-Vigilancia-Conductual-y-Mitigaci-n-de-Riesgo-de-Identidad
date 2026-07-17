import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

export type RiskTimelinePoint = { fecha: string; risk_score_hibrido: number }

function RiskTimeline({ data }: { data: RiskTimelinePoint[] }) {
  return (
    <div className="h-48 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data}>
          <XAxis dataKey="fecha" tick={{ fontSize: 12 }} />
          <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
          <Tooltip />
          <Line type="monotone" dataKey="risk_score_hibrido" stroke="#0f172a" dot />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export default RiskTimeline
