type FormStatusMessageProps = {
  status: 'idle' | 'saving' | 'success' | 'error'
  successText: string
  errors?: string[]
}

function FormStatusMessage({ status, successText, errors = [] }: FormStatusMessageProps) {
  return (
    <>
      {errors.length > 1 && (
        <ul className="list-inside list-disc rounded-md border border-risk-critical-border bg-risk-critical-bg p-3 text-sm text-risk-critical-text">
          {errors.map((msg) => (
            <li key={msg}>{msg}</li>
          ))}
        </ul>
      )}
      {errors.length === 1 && (
        <p className="rounded-md border border-risk-critical-border bg-risk-critical-bg p-3 text-sm text-risk-critical-text">
          {errors[0]}
        </p>
      )}
      {status === 'success' && (
        <p className="rounded-md border border-risk-low-border bg-risk-low-bg p-3 text-sm text-risk-low-text">
          {successText}
        </p>
      )}
    </>
  )
}

export default FormStatusMessage
