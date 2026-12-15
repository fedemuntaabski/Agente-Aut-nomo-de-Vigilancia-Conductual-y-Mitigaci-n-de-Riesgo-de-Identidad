import { Loader2 } from 'lucide-react'

function LoadingState({ label = 'Cargando...' }: { label?: string }) {
  return (
    <p className="flex items-center justify-center gap-2 py-16 text-center text-sm text-text-secondary">
      <Loader2 className="h-4 w-4 animate-spin text-brand" />
      {label}
    </p>
  )
}

export default LoadingState
