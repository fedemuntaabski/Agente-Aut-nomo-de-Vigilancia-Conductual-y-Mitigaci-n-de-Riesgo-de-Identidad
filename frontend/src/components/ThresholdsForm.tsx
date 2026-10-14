import { useMemo, useState } from 'react'
import ThresholdRangeEditor from './ThresholdRangeEditor'
import FormStatusMessage from './FormStatusMessage'
import { derivarNivelOrden, UmbralesConfigWithRulesSchema } from '../types/schemas'
import type { UmbralesConfig } from '../types'

type ThresholdsFormProps = {
  initial: UmbralesConfig
  onSave: (config: UmbralesConfig) => Promise<void>
  readOnly?: boolean
}

function ThresholdsForm({ initial, onSave, readOnly }: ThresholdsFormProps) {
  const [umbrales, setUmbrales] = useState(initial)
  const [errors, setErrors] = useState<string[]>([])
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  // RF-13: orden real derivado de los rangos actuales (limite inferior
  // ascendente) en cada render, no una lista de nombres fija.
  const nivelOrden = useMemo(() => derivarNivelOrden(umbrales), [umbrales])

  function handleRangeChange(nivel: string, low: number, high: number) {
    setStatus('idle')
    setUmbrales((prev) => {
      const next = { ...prev, [nivel]: [low, high] as [number, number] }
      const orden = derivarNivelOrden(prev)
      const idx = orden.indexOf(nivel)
      // Mantiene la contigüidad: si cambia un límite compartido con el nivel
      // vecino, lo propaga para no forzar al usuario a editar dos campos.
      if (low !== prev[nivel][0] && idx > 0) {
        const prevNivel = orden[idx - 1]
        next[prevNivel] = [next[prevNivel][0], low]
      }
      if (high !== prev[nivel][1] && idx < orden.length - 1) {
        const nextNivel = orden[idx + 1]
        next[nextNivel] = [high, next[nextNivel][1]]
      }
      return next
    })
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
