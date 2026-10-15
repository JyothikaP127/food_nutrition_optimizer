import { Icon, type IconName } from './ui/Icon'

/** One recipe fact tile (prep time, cook time, servings). Use inside a <dl>. */
export function Fact({ icon, label, value }: { icon: IconName; label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-cream-100 p-3 sm:p-4">
      <dt className="flex items-center gap-1.5 text-xs font-semibold text-ink-600 sm:text-sm">
        <Icon name={icon} className="h-4 w-4 text-herb-700" />
        {label}
      </dt>
      <dd className="mt-1 font-display text-xl font-semibold text-ink-900 sm:text-2xl">{value}</dd>
    </div>
  )
}
