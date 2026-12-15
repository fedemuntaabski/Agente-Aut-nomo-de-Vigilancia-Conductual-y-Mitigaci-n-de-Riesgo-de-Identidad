import type { ComponentType } from 'react'

type EmptyRowProps = {
  colSpan: number
  icon: ComponentType<{ className?: string }>
  message: string
}

function EmptyRow({ colSpan, icon: Icon, message }: EmptyRowProps) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-3 py-10 text-center text-text-muted">
        <div className="flex flex-col items-center gap-2">
          <Icon className="h-5 w-5" />
          <span className="text-sm">{message}</span>
        </div>
      </td>
    </tr>
  )
}

export default EmptyRow
