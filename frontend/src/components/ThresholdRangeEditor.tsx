import { useState } from 'react'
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

/** Input numerico que aplica el valor recien al salir del campo o con Enter
 * (Esc descarta). Tecla por tecla, un "8" intermedio camino a "80" quedaba
 * por debajo del nivel anterior y desordenaba todo el formulario. Si el padre
 * rechaza el valor, el campo vuelve solo al valor vigente (el draft se limpia). */
function NumeroInput({ value, onCommit, disabled }: { value: number; onCommit: (v: number) => void; disabled?: boolean }) {
  const [draft, setDraft] = useState<string | null>(null)

  function commit() {
    if (draft !== null && draft !== String(value)) onCommit(draft.trim() === '' ? Number.NaN : Number(draft))
    setDraft(null)
  }

  return (
    <input
      type="number"
      value={draft ?? value}
      disabled={disabled}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          commit()
        } else if (e.key === 'Escape') {
          setDraft(null)
        }
      }}
      className={inputClass}
    />
  )
}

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
        <NumeroInput value={low} disabled={lowDisabled || disabled} onCommit={(v) => onChange(v, high)} />
      </label>
      <label className="flex items-center gap-1 text-sm text-text-secondary">
        hasta
        {highFixed ? (
          <input type="text" value="100" disabled title="El último nivel cubre hasta 100, incluido." className={inputClass} />
        ) : (
          <NumeroInput value={high} disabled={disabled} onCommit={(v) => onChange(low, v)} />
        )}
      </label>
    </div>
  )
}

export default ThresholdRangeEditor
