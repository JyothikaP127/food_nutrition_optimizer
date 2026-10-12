import type { ReactNode } from 'react'
import { cn } from '../../lib/styles'
import { Icon } from './Icon'

type ChipTone = 'neutral' | 'have' | 'missing' | 'accent'

const tones: Record<ChipTone, string> = {
  neutral: 'bg-cream-100 text-ink-700 ring-ink-200',
  have: 'bg-herb-50 text-herb-800 ring-herb-200',
  missing: 'bg-paprika-50 text-paprika-800 ring-paprika-200',
  accent: 'bg-saffron-100 text-saffron-800 ring-saffron-200',
}

/** Small rounded label. "have"/"missing" chips also carry an icon so meaning never depends on colour alone. */
export function Chip({ tone = 'neutral', children, className }: { tone?: ChipTone; children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium ring-1 ring-inset',
        tones[tone],
        className,
      )}
    >
      {tone === 'have' && <Icon name="check" className="h-3.5 w-3.5" />}
      {tone === 'missing' && <Icon name="plus" className="h-3.5 w-3.5" />}
      {children}
    </span>
  )
}
