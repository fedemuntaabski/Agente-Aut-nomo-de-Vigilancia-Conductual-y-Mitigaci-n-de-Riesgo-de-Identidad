type ThresholdRangeEditorProps = {
  nivel: 'bajo' | 'medio' | 'alto' | 'critico'
  low: number
  high: number
  onChange: (low: number, high: number) => void
  lowDisabled?: boolean
  disabled?: boolean
}

const NIVEL_ACCENT: Record<string, string> = {
  bajo: 'border-l-2 border-l-risk-low-text',
  medio: 'border-l-2 border-l-risk-medium-text',
  alto: 'border-l-2 border-l-risk-high-text',
  critico: 'border-l-2 border-l-risk-critical-text',
}

const inputClass =
  'w-20 rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted'

function ThresholdRangeEditor({
  nivel,
  low,
  high,
  onChange,
  lowDisabled,
  disabled,
}: ThresholdRangeEditorProps) {
  return (
    <div className={`flex flex-wrap items-center gap-3 rounded-md border border-border bg-surface p-3 ${NIVEL_ACCENT[nivel]}`}>
      <span className="w-20 shrink-0 text-sm font-medium capitalize text-text">{nivel}</span>
      <label className="flex items-center gap-1 text-sm text-text-secondary">
        desde
        <input
          type="number"
          value={low}
          disabled={lowDisabled || disabled}
          onChange={(e) => onChange(Number(e.target.value), high)}
          className={inputClass}
        />
      </label>
      <label className="flex items-center gap-1 text-sm text-text-secondary">
        hasta
        <input
          type="number"
          value={high}
          disabled={disabled}
          onChange={(e) => onChange(low, Number(e.target.value))}
          className={inputClass}
        />
      </label>
    </div>
  )
}

export default ThresholdRangeEditor
