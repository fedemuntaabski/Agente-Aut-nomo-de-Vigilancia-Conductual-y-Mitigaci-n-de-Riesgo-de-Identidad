import { useNivelOrden } from '../hooks/useNivelOrden'
import { nivelAccentClassName, nivelLabel } from '../lib/nivelDisplay'

type ThresholdRangeEditorProps = {
  nivel: string
  low: number
  high: number
  onChange: (low: number, high: number) => void
  lowDisabled?: boolean
  /** Ultimo nivel: el techo es fijo (la API exige > 100, se guarda 100.0001);
   * se muestra 100 de solo lectura y el valor real viaja intacto en el PUT. */
  highFixed?: boolean
  disabled?: boolean
}

const inputClass =
  'w-20 rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted'

function ThresholdRangeEditor({
  nivel,
  low,
  high,
  onChange,
  lowDisabled,
  highFixed,
  disabled,
}: ThresholdRangeEditorProps) {
  const nivelOrden = useNivelOrden()
  return (
    <div className={`flex flex-wrap items-center gap-3 rounded-md bg-bg p-3 ${nivelAccentClassName(nivel, nivelOrden)}`}>
      <span className="w-20 shrink-0 text-sm font-medium text-text">{nivelLabel(nivel)}</span>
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
        {highFixed ? (
          <input type="text" value="100" disabled title="El último nivel cubre hasta 100, incluido." className={inputClass} />
        ) : (
          <input
            type="number"
            value={high}
            disabled={disabled}
            onChange={(e) => onChange(low, Number(e.target.value))}
            className={inputClass}
          />
        )}
      </label>
    </div>
  )
}

export default ThresholdRangeEditor
