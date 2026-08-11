import type { ReactNode } from 'react'

function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  // Evita que dos utilidades p-* (la de acá y la del caller) convivan en el
  // mismo className: con Tailwind eso deja el resultado a merced del orden de
  // generación del CSS, no del orden en el string. Si el caller pasa su propio
  // padding, se omite el default en vez de concatenarlo.
  const padding = /\bp[xy]?-/.test(className) ? '' : 'p-4'
  return (
    <div className={`rounded-md border border-border bg-surface shadow-card-sm ${padding} ${className}`}>
      {children}
    </div>
  )
}

export default Card
