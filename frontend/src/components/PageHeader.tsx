import type { ComponentType, ReactNode } from 'react'

type PageHeaderProps = {
  icon: ComponentType<{ className?: string }>
  title: ReactNode
  description?: string
}

function PageHeader({ icon: Icon, title, description }: PageHeaderProps) {
  return (
    <div className="mb-6 flex items-start gap-3 border-b border-border pb-4">
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-brand/10 text-brand">
        <Icon className="h-5 w-5" />
      </span>
      <div>
        <h1 className="page-title text-text">{title}</h1>
        {description && <p className="mt-1 text-sm text-text-secondary">{description}</p>}
      </div>
    </div>
  )
}

export default PageHeader
