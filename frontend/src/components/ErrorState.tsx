import { AlertTriangle } from 'lucide-react'

function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2 rounded-md border border-risk-critical-border bg-risk-critical-bg px-4 py-3 text-sm text-risk-critical-text">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <p>{message}</p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-2 font-medium underline transition-colors hover:text-risk-critical-text/80"
          >
            Reintentar
          </button>
        )}
      </div>
    </div>
  )
}

export default ErrorState
