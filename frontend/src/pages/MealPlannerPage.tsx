import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { Button } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { PreviewNotice } from '../components/ui/States'
import { cardClasses, cn, inputClasses } from '../lib/styles'
import { dateKey, formatWeekRange, weekDays } from '../lib/week'

const MEAL_SLOTS = [
  { key: 'breakfast', label: 'Breakfast', dot: 'bg-saffron-400' },
  { key: 'lunch', label: 'Lunch', dot: 'bg-herb-500' },
  { key: 'dinner', label: 'Dinner', dot: 'bg-paprika-500' },
  { key: 'snacks', label: 'Snacks', dot: 'bg-herb-300' },
] as const

type MealSlot = (typeof MEAL_SLOTS)[number]

const MAX_MEAL_LENGTH = 80

const weekdayFormat = new Intl.DateTimeFormat(undefined, { weekday: 'long' })
const dayFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })

const entryKey = (day: Date, slot: MealSlot['key']) => `${dateKey(day)}:${slot}`

export default function MealPlannerPage() {
  const [today] = useState(() => new Date())
  const [weekOffset, setWeekOffset] = useState(0)
  // In-memory only: plans reset when the page is left. Persistence arrives with accounts + database.
  const [plan, setPlan] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState<string | null>(null)

  const days = weekDays(today, weekOffset)
  const weekKeys = days.flatMap((day) => MEAL_SLOTS.map((slot) => entryKey(day, slot.key)))
  const plannedCount = weekKeys.filter((key) => plan[key]).length

  function saveEntry(key: string, text: string) {
    const value = text.trim().slice(0, MAX_MEAL_LENGTH)
    setPlan((current) => {
      const next = { ...current }
      if (value) next[key] = value
      else delete next[key]
      return next
    })
    setEditing(null)
  }

  function clearWeek() {
    setPlan((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !weekKeys.includes(key))))
    setEditing(null)
  }

  return (
    <>
      <title>Meal planner · Food Intelligence</title>
      <PageHeader
        eyebrow="Planning"
        icon="calendar"
        title="Meal planner"
        description="Map out breakfast, lunch, dinner and snacks for the week ahead."
      />

      <Container className="py-10 sm:py-12">
        <PreviewNotice title="Plans aren't saved yet">
          You can fill in this week's plan, but it is kept only while this page is open. Saving plans to your
          account arrives with user accounts and the database in later phases.
        </PreviewNotice>

        {/* Week toolbar */}
        <div className="mt-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              className="w-9 px-0"
              onClick={() => setWeekOffset((w) => w - 1)}
              aria-label="Previous week"
            >
              <Icon name="chevronLeft" className="h-4 w-4" />
            </Button>
            <h2 className="min-w-48 text-center font-display text-xl font-semibold text-ink-900" aria-live="polite">
              {formatWeekRange(days)}
            </h2>
            <Button
              variant="secondary"
              size="sm"
              className="w-9 px-0"
              onClick={() => setWeekOffset((w) => w + 1)}
              aria-label="Next week"
            >
              <Icon name="chevronRight" className="h-4 w-4" />
            </Button>
            {weekOffset !== 0 && (
              <Button variant="ghost" size="sm" onClick={() => setWeekOffset(0)}>
                This week
              </Button>
            )}
          </div>
          <div className="flex items-center gap-4">
            <p className="text-sm text-ink-600">
              <span className="font-semibold text-ink-900">{plannedCount}</span> of {weekKeys.length} meals planned
            </p>
            <Button variant="secondary" size="sm" onClick={clearWeek} disabled={plannedCount === 0}>
              <Icon name="trash" className="h-4 w-4" />
              Clear week
            </Button>
          </div>
        </div>

        {/* Days */}
        <ol className="mt-6 space-y-4">
          {days.map((day) => {
            const isToday = dateKey(day) === dateKey(today)
            const dayName = weekdayFormat.format(day)
            return (
              <li
                key={dateKey(day)}
                className={cn(
                  cardClasses,
                  'grid gap-4 p-4 sm:p-5 lg:grid-cols-[150px_repeat(4,1fr)] lg:items-stretch',
                  isToday && 'ring-2 ring-herb-600',
                )}
              >
                <div className="flex items-baseline gap-2 lg:flex-col lg:gap-0">
                  <h3 className="font-display text-lg font-semibold text-ink-900">{dayName}</h3>
                  <p className="text-sm text-ink-500">
                    {dayFormat.format(day)}
                    {isToday && (
                      <span className="ml-2 rounded-full bg-herb-100 px-2 py-0.5 text-xs font-semibold text-herb-800">
                        Today
                      </span>
                    )}
                  </p>
                </div>
                <div className="grid gap-3 sm:grid-cols-2 lg:contents">
                  {MEAL_SLOTS.map((slot) => {
                    const key = entryKey(day, slot.key)
                    return (
                      <MealSlotCell
                        key={key}
                        slot={slot}
                        dayLabel={`${dayName} ${dayFormat.format(day)}`}
                        value={plan[key]}
                        isEditing={editing === key}
                        onEdit={() => setEditing(key)}
                        onCancel={() => setEditing(null)}
                        onSave={(text) => saveEntry(key, text)}
                      />
                    )
                  })}
                </div>
              </li>
            )
          })}
        </ol>
      </Container>
    </>
  )
}

type MealSlotCellProps = {
  slot: MealSlot
  dayLabel: string
  value: string | undefined
  isEditing: boolean
  onEdit: () => void
  onCancel: () => void
  onSave: (text: string) => void
}

function MealSlotCell({ slot, dayLabel, value, isEditing, onEdit, onCancel, onSave }: MealSlotCellProps) {
  const [draft, setDraft] = useState(value ?? '')
  const inputId = `meal-${dayLabel.replace(/\W+/g, '-')}-${slot.key}`

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSave(draft)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') {
      setDraft(value ?? '')
      onCancel()
    }
  }

  const heading = (
    <p className="flex items-center gap-2 text-xs font-semibold tracking-wide text-ink-500 uppercase">
      <span className={cn('h-2 w-2 rounded-full', slot.dot)} aria-hidden="true" />
      {slot.label}
    </p>
  )

  if (isEditing) {
    return (
      <form onSubmit={handleSubmit} className="rounded-2xl bg-cream-100 p-3">
        <label htmlFor={inputId} className="block">
          {heading}
          <span className="sr-only">for {dayLabel}</span>
        </label>
        <input
          id={inputId}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={MAX_MEAL_LENGTH}
          placeholder="e.g. Veggie omelette"
          autoFocus
          className={cn(inputClasses, 'mt-2 py-2 text-sm')}
        />
        <div className="mt-2 flex gap-2">
          <Button type="submit" size="sm" className="h-8 px-3">
            Save
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-8 px-3"
            onClick={() => {
              setDraft(value ?? '')
              onCancel()
            }}
          >
            Cancel
          </Button>
        </div>
      </form>
    )
  }

  if (value) {
    return (
      <div className="flex flex-col rounded-2xl bg-cream-100 p-3">
        {heading}
        <p className="mt-2 flex-1 font-medium break-words text-ink-900">{value}</p>
        <div className="mt-2 flex gap-1">
          <button
            type="button"
            onClick={() => {
              setDraft(value)
              onEdit()
            }}
            className="rounded-full px-2.5 py-1 text-xs font-semibold text-herb-700 hover:bg-herb-50"
            aria-label={`Edit ${slot.label.toLowerCase()} for ${dayLabel}`}
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => onSave('')}
            className="rounded-full px-2.5 py-1 text-xs font-semibold text-paprika-700 hover:bg-paprika-50"
            aria-label={`Remove ${slot.label.toLowerCase()} for ${dayLabel}`}
          >
            Remove
          </button>
        </div>
      </div>
    )
  }

  return (
    <button
      type="button"
      onClick={() => {
        setDraft('')
        onEdit()
      }}
      className="group flex min-h-24 flex-col rounded-2xl border-2 border-dashed border-ink-200 p-3 text-left transition-colors hover:border-herb-300 hover:bg-herb-50"
      aria-label={`Add ${slot.label.toLowerCase()} for ${dayLabel}`}
    >
      {heading}
      <span className="mt-auto inline-flex items-center gap-1 pt-2 text-sm font-semibold text-herb-700">
        <Icon name="plus" className="h-4 w-4" />
        Add
      </span>
    </button>
  )
}
