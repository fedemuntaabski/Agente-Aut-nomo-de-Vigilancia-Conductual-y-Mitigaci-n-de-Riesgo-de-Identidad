import { CheckCircle2, XCircle } from 'lucide-react'

type StatusPillProps = {
  ok: boolean | null
  label: { ok: string; fail: string; neutral?: string }
}

function StatusPill({ ok, label }: StatusPillProps) {
  if (ok === null) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-border px-2 py-1 text-xs font-medium text-text-secondary">
        {label.neutral ?? '—'}
      </span>
    )
  }

  const style = ok
    ? 'border-risk-low-border bg-risk-low-bg text-risk-low-text'
    : 'border-risk-critical-border bg-risk-critical-bg text-risk-critical-text'

  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 text-xs font-medium ${style}`}>
      {ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
      {ok ? label.ok : label.fail}
    </span>
  )
}

export default StatusPill
