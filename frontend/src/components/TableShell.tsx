import type { ReactNode } from 'react'

function TableShell({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-md border border-border shadow-card-sm">{children}</div>
  )
}

export default TableShell
