import { Icon } from './ui/Icon'

type ServingControlProps = {
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
  label?: string
}

/** Accessible stepper for choosing a number of servings. */
export function ServingControl({ value, onChange, min = 1, max = 12, label = 'Servings' }: ServingControlProps) {
  const clamp = (n: number) => Math.min(max, Math.max(min, n))

  return (
    <div role="group" aria-label={label} className="inline-flex items-center gap-3">
      <span className="text-sm font-semibold text-ink-700">{label}</span>
      <div className="inline-flex items-center rounded-full bg-white ring-1 ring-ink-200">
        <button
          type="button"
          onClick={() => onChange(clamp(value - 1))}
          disabled={value <= min}
          aria-label="Decrease servings"
          className="flex h-9 w-9 items-center justify-center rounded-full text-herb-800 hover:bg-herb-50 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <Icon name="minus" className="h-4 w-4" />
        </button>
        <output aria-live="polite" className="w-8 text-center font-semibold text-ink-900 tabular-nums">
          {value}
        </output>
        <button
          type="button"
          onClick={() => onChange(clamp(value + 1))}
          disabled={value >= max}
          aria-label="Increase servings"
          className="flex h-9 w-9 items-center justify-center rounded-full text-herb-800 hover:bg-herb-50 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <Icon name="plus" className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}
