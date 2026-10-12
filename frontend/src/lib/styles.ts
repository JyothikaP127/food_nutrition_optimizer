// Shared class-name helpers so buttons, cards and inputs look identical everywhere.

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(' ')
}

export type ButtonVariant = 'primary' | 'accent' | 'secondary' | 'ghost'
export type ButtonSize = 'sm' | 'md' | 'lg'

const buttonBase =
  'inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50'

const buttonVariants: Record<ButtonVariant, string> = {
  primary: 'bg-herb-800 text-white shadow-sm hover:bg-herb-900',
  accent: 'bg-paprika-600 text-white shadow-sm hover:bg-paprika-700',
  secondary:
    'bg-white text-ink-800 shadow-xs ring-1 ring-ink-200 ring-inset hover:bg-cream-100 hover:ring-ink-300',
  ghost: 'text-herb-800 hover:bg-herb-50',
}

const buttonSizes: Record<ButtonSize, string> = {
  sm: 'h-9 px-4 text-sm',
  md: 'h-11 px-5 text-sm',
  lg: 'h-13 px-7 text-base',
}

export function buttonClasses(
  variant: ButtonVariant = 'primary',
  size: ButtonSize = 'md',
  className?: string,
): string {
  return cn(buttonBase, buttonVariants[variant], buttonSizes[size], className)
}

export const cardClasses = 'rounded-3xl border border-ink-100 bg-white shadow-sm shadow-ink-900/5'

export const inputClasses =
  'block w-full rounded-xl border border-ink-300 bg-white px-4 py-2.5 text-ink-900 shadow-xs placeholder:text-ink-500 focus:border-herb-600 focus:ring-3 focus:ring-herb-200 focus:outline-none'

export const labelClasses = 'block text-sm font-semibold text-ink-800'
