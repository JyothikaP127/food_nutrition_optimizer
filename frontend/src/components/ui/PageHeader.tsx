import type { ReactNode } from 'react'
import { Container } from './Container'
import { Icon, type IconName } from './Icon'

type PageHeaderProps = {
  eyebrow: string
  icon: IconName
  title: string
  description: ReactNode
  children?: ReactNode
}

/** Shared top band for every inner page, so all pages open the same way. */
export function PageHeader({ eyebrow, icon, title, description, children }: PageHeaderProps) {
  return (
    <header className="relative overflow-hidden border-b border-cream-200 bg-cream-100">
      <div
        className="absolute -top-24 -right-16 h-64 w-64 rounded-full bg-herb-100 opacity-80"
        aria-hidden="true"
      />
      <div className="absolute -bottom-20 left-1/3 h-40 w-40 rounded-full bg-saffron-100" aria-hidden="true" />
      <Container className="relative py-10 sm:py-14">
        <p className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1 text-sm font-semibold text-herb-700 ring-1 ring-herb-100">
          <Icon name={icon} className="h-4 w-4" />
          {eyebrow}
        </p>
        <h1 className="mt-4 font-display text-4xl font-semibold tracking-tight text-ink-900 sm:text-5xl">
          {title}
        </h1>
        <div className="mt-3 max-w-2xl text-lg text-ink-600">{description}</div>
        {children && <div className="mt-6">{children}</div>}
      </Container>
    </header>
  )
}
