import { useMemo, useState } from 'react'
import ThresholdRangeEditor from './ThresholdRangeEditor'
import FormStatusMessage from './FormStatusMessage'
import { derivarNivelOrden, UmbralesConfigWithRulesSchema } from '../types/schemas'
import type { UmbralesConfig } from '../types'
import { nivelLabel } from '../lib/nivelDisplay'

type ThresholdsFormProps = {
  initial: UmbralesConfig
  onSave: (config: UmbralesConfig) => Promise<void>
  readOnly?: boolean
}

function ThresholdsForm({ initial, onSave, readOnly }: ThresholdsFormProps) {
  const [umbrales, setUmbrales] = useState(initial)
  const [errors, setErrors] = useState<string[]>([])
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  // RF-13: orden real derivado de los rangos (limite inferior ascendente), no
  // una lista de nombres fija. Se toma de la config cargada y queda FIJO
  // mientras se edita: recalcularlo con cada cambio reordenaba las filas si un
  // valor quedaba por debajo del nivel anterior (ej. Alto "desde 8").
  const nivelOrden = useMemo(() => derivarNivelOrden(initial), [initial])

  /** Aplica un cambio solo si respeta el orden (cada limite queda entre el del
   * nivel de abajo y el de arriba); si no, lo rechaza con un mensaje y el
   * campo vuelve a su valor. Asi Alto nunca puede quedar por debajo de Medio. */
  function handleRangeChange(nivel: string, low: number, high: number) {
    const idx = nivelOrden.indexOf(nivel)
    const [prevLow, prevHigh] = umbrales[nivel]
    const label = nivelLabel(nivel)
    let error: string | null = null
    const next = { ...umbrales, [nivel]: [low, high] as [number, number] }

    if (low !== prevLow) {
      const piso = idx > 0 ? umbrales[nivelOrden[idx - 1]][0] : 0
      if (!Number.isFinite(low)) error = `Ingresá un número en "${label} desde".`
      // El techo del ultimo nivel se guarda como 100.0001 (la API exige > 100); al usuario se le muestra 100.
      else if (!(low > piso && low < high))
        error = `"${label} desde" tiene que ser mayor que ${piso} y ${high > 100 ? 'como máximo 100' : `menor que ${high}`}, para respetar el orden de los niveles.`
      // Contigüidad: el "hasta" del nivel de abajo sigue al "desde" de este.
      else if (idx > 0) next[nivelOrden[idx - 1]] = [next[nivelOrden[idx - 1]][0], low]
    }
    if (high !== prevHigh) {
      const techo = idx < nivelOrden.length - 1 ? umbrales[nivelOrden[idx + 1]][1] : Number.POSITIVE_INFINITY
      if (!Number.isFinite(high)) error = `Ingresá un número en "${label} hasta".`
      else if (!(high > low && high < techo))
        error = `"${label} hasta" tiene que ser mayor que ${low} y ${techo > 100 ? 'como máximo 100' : `menor que ${techo}`}, para respetar el orden de los niveles.`
      else if (idx < nivelOrden.length - 1) next[nivelOrden[idx + 1]] = [high, next[nivelOrden[idx + 1]][1]]
    }

    if (error) {
      setErrors([error])
      setStatus('error')
      return
    }
    setErrors([])
    setStatus('idle')
    setUmbrales(next)
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const result = UmbralesConfigWithRulesSchema.safeParse(umbrales)
    if (!result.success) {
      setErrors(result.error.issues.map((issue) => issue.message))
      setStatus('error')
      return
    }
    setErrors([])
    setStatus('saving')
    try {
      await onSave(umbrales)
      setStatus('success')
    } catch (err) {
      setErrors([(err as Error).message])
      setStatus('error')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {nivelOrden.map((nivel, idx) => (
        <ThresholdRangeEditor
          key={nivel}
          nivel={nivel}
          low={umbrales[nivel][0]}
          high={umbrales[nivel][1]}
          onChange={(low, high) => handleRangeChange(nivel, low, high)}
          lowDisabled={idx === 0}
          highFixed={idx === nivelOrden.length - 1}
          disabled={readOnly}
        />
      ))}

      <FormStatusMessage status={status} successText="Umbrales guardados." errors={errors} />

      <button
        type="submit"
        disabled={status === 'saving' || readOnly}
        className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
      >
        {status === 'saving' ? 'Guardando...' : 'Guardar umbrales'}
      </button>
    </form>
  )
}

export default ThresholdsForm
