import type { ReactNode } from 'react'
import { cn } from '../../lib/styles'
import { Icon, type IconName } from './Icon'

type StateProps = {
  icon?: IconName
  title: string
  description?: ReactNode
  actions?: ReactNode
  illustration?: ReactNode
  className?: string
  /** Use 'h1' when the state replaces the whole page content (e.g. "Recipe not found"). */
  headingLevel?: 'h1' | 'h2'
}

/** Friendly placeholder shown when a section has nothing to display yet. */
export function EmptyState({ icon = 'basket', title, description, actions, illustration, className, headingLevel = 'h2' }: StateProps) {
  const Heading = headingLevel
  return (
    <div
      className={cn(
        'flex flex-col items-center rounded-3xl border-2 border-dashed border-ink-200 bg-white/60 px-6 py-12 text-center',
        className,
      )}
    >
      {illustration ?? (
        <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-herb-50 text-herb-700">
          <Icon name={icon} className="h-7 w-7" />
        </span>
      )}
      <Heading className="mt-5 font-display text-2xl font-semibold text-ink-900">{title}</Heading>
      {description && <div className="mt-2 max-w-md text-ink-600">{description}</div>}
      {actions && <div className="mt-6 flex flex-wrap justify-center gap-3">{actions}</div>}
    </div>
  )
}

/** Error message with optional recovery actions. Announced to screen readers. */
export function ErrorState({ title, description, actions, className, headingLevel = 'h2' }: Omit<StateProps, 'icon' | 'illustration'>) {
  const Heading = headingLevel
  return (
    <div
      role="alert"
      className={cn(
        'flex flex-col items-center rounded-3xl border border-paprika-200 bg-paprika-50 px-6 py-12 text-center',
        className,
      )}
    >
      <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white text-paprika-700">
        <Icon name="alert" className="h-7 w-7" />
      </span>
      <Heading className="mt-5 font-display text-2xl font-semibold text-ink-900">{title}</Heading>
      {description && <div className="mt-2 max-w-md text-ink-700">{description}</div>}
      {actions && <div className="mt-6 flex flex-wrap justify-center gap-3">{actions}</div>}
    </div>
  )
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        'inline-block h-5 w-5 animate-spin rounded-full border-2 border-current border-r-transparent',
        className,
      )}
      aria-hidden="true"
    />
  )
}

/** Full-area loading indicator used while a page's code is downloading. */
export function PageLoader({ label = 'Loading page…' }: { label?: string }) {
  return (
    <div role="status" className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-herb-700">
      <Spinner className="h-8 w-8" />
      <span className="text-sm font-medium text-ink-600">{label}</span>
    </div>
  )
}

/**
 * Clearly labelled notice for features that are only laid out, not connected yet.
 * Used so placeholder content is never mistaken for real data.
 */
export function PreviewNotice({ title, children, className }: { title: string; children: ReactNode; className?: string }) {
  return (
    <aside
      className={cn(
        'flex gap-3 rounded-2xl border border-saffron-200 bg-saffron-50 p-4 text-sm text-ink-700',
        className,
      )}
    >
      <Icon name="info" className="mt-0.5 text-saffron-600" />
      <div>
        <p className="font-semibold text-ink-900">{title}</p>
        <div className="mt-1">{children}</div>
      </div>
    </aside>
  )
}
