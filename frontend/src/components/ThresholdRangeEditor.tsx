type ThresholdRangeEditorProps = {
  nivel: 'bajo' | 'medio' | 'alto' | 'critico'
  low: number
  high: number
  onChange: (low: number, high: number) => void
  lowDisabled?: boolean
}

function ThresholdRangeEditor({ nivel, low, high, onChange, lowDisabled }: ThresholdRangeEditorProps) {
  return (
    <div className="flex items-center gap-3 rounded-md border border-slate-200 p-3">
      <span className="w-20 shrink-0 text-sm font-medium capitalize text-slate-700">{nivel}</span>
      <label className="flex items-center gap-1 text-sm text-slate-500">
        desde
        <input
          type="number"
          value={low}
          disabled={lowDisabled}
          onChange={(e) => onChange(Number(e.target.value), high)}
          className="w-20 rounded-md border border-slate-300 px-2 py-1 text-slate-900 disabled:bg-slate-100 disabled:text-slate-400"
        />
      </label>
      <label className="flex items-center gap-1 text-sm text-slate-500">
        hasta
        <input
          type="number"
          value={high}
          onChange={(e) => onChange(low, Number(e.target.value))}
          className="w-20 rounded-md border border-slate-300 px-2 py-1 text-slate-900"
        />
      </label>
    </div>
  )
}

export default ThresholdRangeEditor
