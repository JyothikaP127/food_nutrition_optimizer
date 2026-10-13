import { useEffect, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link } from 'react-router'
import { Button, ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { ErrorState, PreviewNotice, Spinner } from '../components/ui/States'
import {
  ApiError,
  clearMeal,
  clearMealRange,
  getFavorites,
  getMealPlan,
  setMeal,
  type MealSlotKey,
  type PlanEntry,
  type SavedRecipe,
} from '../lib/api'
import { useAuth } from '../lib/authContext'
import { cardClasses, cn, inputClasses } from '../lib/styles'
import { useApi } from '../lib/useApi'
import { dateKey, formatWeekRange, weekDays } from '../lib/week'

const MEAL_SLOTS = [
  { key: 'breakfast', label: 'Breakfast', dot: 'bg-saffron-400' },
  { key: 'lunch', label: 'Lunch', dot: 'bg-herb-500' },
  { key: 'dinner', label: 'Dinner', dot: 'bg-paprika-500' },
  { key: 'snacks', label: 'Snacks', dot: 'bg-herb-300' },
] as const satisfies readonly { key: MealSlotKey; label: string; dot: string }[]

type MealSlot = (typeof MEAL_SLOTS)[number]

const MAX_MEAL_LENGTH = 80
const MAX_SERVINGS = 50

const weekdayFormat = new Intl.DateTimeFormat(undefined, { weekday: 'long' })
const dayFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })

const entryKey = (day: string, slot: MealSlotKey) => `${day}:${slot}`

/** What a cell shows. Signed-out plans only ever have notes (kept in memory). */
type Cell = Pick<PlanEntry, 'note' | 'servings' | 'recipe' | 'recipe_unavailable'>
type Draft = { note: string; recipeSlug: string; servings: string }

export default function MealPlannerPage() {
  const { state: auth, sessionExpired } = useAuth()
  const signedIn = auth.status === 'signedIn'
  const [today] = useState(() => new Date())
  const [weekOffset, setWeekOffset] = useState(0)
  const [editing, setEditing] = useState<string | null>(null)
  const [localPlan, setLocalPlan] = useState<Record<string, Cell>>({}) // signed out: in memory only
  const [saved, setSaved] = useState<Record<string, Cell | null>>({}) // signed in: changes made since loading
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const days = weekDays(today, weekOffset)
  const start = dateKey(days[0])
  const end = dateKey(days[days.length - 1])
  const remote = useApi(signedIn ? `plan:${auth.email}:${start}` : null, (signal) => getMealPlan(start, end, signal))
  const favorites = useApi(signedIn ? `favorites:${auth.email}` : null, (signal) => getFavorites(signal))

  const expired =
    (remote.state.status === 'error' && remote.state.httpStatus === 401) ||
    (favorites.state.status === 'error' && favorites.state.httpStatus === 401)
  useEffect(() => {
    if (expired) sessionExpired()
  }, [expired, sessionExpired])

  // Start from a clean slate whenever the loaded week (or user) changes.
  const [loadedKey, setLoadedKey] = useState<string | null>(null)
  const currentKey = signedIn ? `${auth.email}:${start}` : null
  if (currentKey !== loadedKey) {
    setLoadedKey(currentKey)
    setSaved({})
    setEditing(null)
  }

  const fromServer: Record<string, Cell> = {}
  if (remote.state.status === 'success') {
    for (const e of remote.state.data) fromServer[entryKey(e.date, e.slot)] = e
  }
  function cellFor(key: string): Cell | undefined {
    if (!signedIn) return localPlan[key]
    if (key in saved) return saved[key] ?? undefined
    return fromServer[key]
  }

  const weekKeys = days.flatMap((day) => MEAL_SLOTS.map((slot) => entryKey(dateKey(day), slot.key)))
  const plannedCount = weekKeys.filter((key) => cellFor(key)).length
  // Nothing is editable until we know whether this is a saved (signed-in) or an in-memory (signed-out) plan.
  const ready = auth.status !== 'loading' && (!signedIn || remote.state.status === 'success')

  function handleError(err: unknown, fallback: string) {
    if (err instanceof ApiError && err.status === 401) sessionExpired()
    setError(err instanceof ApiError ? err.message : fallback)
  }

  async function saveEntry(day: string, slot: MealSlotKey, draft: Draft) {
    const key = entryKey(day, slot)
    const note = draft.note.trim().slice(0, MAX_MEAL_LENGTH)
    const servings = draft.recipeSlug && draft.servings ? Number(draft.servings) : null
    setError(null)
    if (!signedIn) {
      setLocalPlan((current) => {
        const next = { ...current }
        if (note) next[key] = { note, servings: null, recipe: null, recipe_unavailable: false }
        else delete next[key]
        return next
      })
      setEditing(null)
      return
    }
    setBusyKey(key)
    try {
      if (!note && !draft.recipeSlug) {
        await clearMeal(day, slot, auth.csrf)
        setSaved((s) => ({ ...s, [key]: null }))
      } else {
        const entry = await setMeal(day, slot, { note: note || null, recipe_slug: draft.recipeSlug || null, servings }, auth.csrf)
        setSaved((s) => ({ ...s, [key]: entry }))
      }
      setEditing(null)
    } catch (err) {
      handleError(err, 'Saving the meal failed. Please try again.')
    } finally {
      setBusyKey(null)
    }
  }

  async function clearWeek() {
    setError(null)
    setEditing(null)
    if (!signedIn) {
      setLocalPlan((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !weekKeys.includes(key))))
      return
    }
    setBusyKey('week')
    try {
      await clearMealRange(start, end, auth.csrf)
      setSaved(Object.fromEntries(weekKeys.map((key) => [key, null])))
    } catch (err) {
      handleError(err, 'Clearing the week failed. Please try again.')
    } finally {
      setBusyKey(null)
    }
  }

  const favoriteList = favorites.state.status === 'success' ? favorites.state.data : []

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
        {auth.status === 'signedOut' && (
          <PreviewNotice title="Sign in to save your plan">
            You can fill in this week's plan now, but it is kept only while this page is open.{' '}
            <Link to="/sign-in?next=%2Fmeal-planner" className="font-semibold underline">
              Sign in
            </Link>{' '}
            or{' '}
            <Link to="/register" className="font-semibold underline">
              create an account
            </Link>{' '}
            to save plans and add your favorite recipes to them.
          </PreviewNotice>
        )}
        {signedIn && favorites.state.status === 'success' && favoriteList.length === 0 && (
          <p className="rounded-xl bg-herb-50 px-4 py-3 text-sm text-herb-900">
            Tip: recipes you <ButtonLink to="/recipes" variant="ghost" size="sm" className="h-auto px-1 py-0 underline">save to favorites</ButtonLink>{' '}
            can be added to your plan.
          </p>
        )}

        {/* Week toolbar */}
        <div className="mt-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" className="w-9 px-0" onClick={() => setWeekOffset((w) => w - 1)} aria-label="Previous week">
              <Icon name="chevronLeft" className="h-4 w-4" />
            </Button>
            <h2 className="min-w-48 text-center font-display text-xl font-semibold text-ink-900" aria-live="polite">
              {formatWeekRange(days)}
            </h2>
            <Button variant="secondary" size="sm" className="w-9 px-0" onClick={() => setWeekOffset((w) => w + 1)} aria-label="Next week">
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
            <Button variant="secondary" size="sm" onClick={clearWeek} disabled={plannedCount === 0 || busyKey !== null || !ready}>
              <Icon name="trash" className="h-4 w-4" />
              Clear week
            </Button>
          </div>
        </div>

        {error && (
          <p role="alert" className="mt-6 rounded-xl bg-paprika-50 px-4 py-3 text-sm text-paprika-900">
            {error}
          </p>
        )}

        {(auth.status === 'loading' || (signedIn && (remote.state.status === 'loading' || remote.state.status === 'idle'))) && (
          <p role="status" className="mt-8 flex items-center gap-2 text-ink-600">
            <Spinner className="h-5 w-5" /> Loading your plan…
          </p>
        )}
        {signedIn && remote.state.status === 'error' && !expired && (
          <ErrorState
            className="mt-8"
            title="Couldn't load your meal plan"
            description={<p>{remote.state.message}</p>}
            actions={
              <Button variant="secondary" onClick={remote.reload}>
                <Icon name="refresh" className="h-4 w-4" /> Try again
              </Button>
            }
          />
        )}

        {ready && (
          <ol className="mt-6 space-y-4">
            {days.map((day) => {
              const dayKey = dateKey(day)
              const isToday = dayKey === dateKey(today)
              const dayName = weekdayFormat.format(day)
              return (
                <li
                  key={dayKey}
                  className={cn(cardClasses, 'grid gap-4 p-4 sm:p-5 lg:grid-cols-[150px_repeat(4,1fr)] lg:items-stretch', isToday && 'ring-2 ring-herb-600')}
                >
                  <div className="flex items-baseline gap-2 lg:flex-col lg:gap-0">
                    <h3 className="font-display text-lg font-semibold text-ink-900">{dayName}</h3>
                    <p className="text-sm text-ink-500">
                      {dayFormat.format(day)}
                      {isToday && (
                        <span className="ml-2 rounded-full bg-herb-100 px-2 py-0.5 text-xs font-semibold text-herb-800">Today</span>
                      )}
                    </p>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:contents">
                    {MEAL_SLOTS.map((slot) => {
                      const key = entryKey(dayKey, slot.key)
                      return (
                        <MealSlotCell
                          key={key}
                          slot={slot}
                          dayLabel={`${dayName} ${dayFormat.format(day)}`}
                          value={cellFor(key)}
                          favorites={signedIn ? favoriteList : null}
                          isEditing={editing === key}
                          busy={busyKey === key}
                          onEdit={() => setEditing(key)}
                          onCancel={() => setEditing(null)}
                          onSave={(draft) => saveEntry(dayKey, slot.key, draft)}
                        />
                      )
                    })}
                  </div>
                </li>
              )
            })}
          </ol>
        )}
      </Container>
    </>
  )
}

type MealSlotCellProps = {
  slot: MealSlot
  dayLabel: string
  value: Cell | undefined
  /** Saved recipes that can be planned (null when signed out). */
  favorites: SavedRecipe[] | null
  isEditing: boolean
  busy: boolean
  onEdit: () => void
  onCancel: () => void
  onSave: (draft: Draft) => void
}

function draftFrom(value: Cell | undefined): Draft {
  return { note: value?.note ?? '', recipeSlug: value?.recipe?.slug ?? '', servings: value?.servings ? String(value.servings) : '' }
}

function MealSlotCell({ slot, dayLabel, value, favorites, isEditing, busy, onEdit, onCancel, onSave }: MealSlotCellProps) {
  const [draft, setDraft] = useState<Draft>(() => draftFrom(value))
  const idBase = `meal-${dayLabel.replace(/\W+/g, '-')}-${slot.key}`

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSave(draft)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === 'Escape') {
      setDraft(draftFrom(value))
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
    // Keep the currently planned recipe selectable even if it was removed from favorites since.
    const options = [...(favorites ?? [])]
    if (value?.recipe && !options.some((f) => f.slug === value.recipe?.slug)) {
      options.unshift({ slug: value.recipe.slug, title: value.recipe.title } as SavedRecipe)
    }
    return (
      <form onSubmit={handleSubmit} onKeyDown={handleKeyDown} className="rounded-2xl bg-cream-100 p-3" aria-busy={busy}>
        <label htmlFor={`${idBase}-note`} className="block">
          {heading}
          <span className="sr-only">for {dayLabel}</span>
        </label>
        <input
          id={`${idBase}-note`}
          value={draft.note}
          onChange={(event) => setDraft((d) => ({ ...d, note: event.target.value }))}
          maxLength={MAX_MEAL_LENGTH}
          placeholder="e.g. Veggie omelette"
          autoFocus
          className={cn(inputClasses, 'mt-2 py-2 text-sm')}
        />
        {favorites !== null && options.length > 0 && (
          <div className="mt-2 grid grid-cols-[1fr_auto] gap-2">
            <label className="sr-only" htmlFor={`${idBase}-recipe`}>
              Saved recipe for {slot.label.toLowerCase()} on {dayLabel}
            </label>
            <select
              id={`${idBase}-recipe`}
              value={draft.recipeSlug}
              onChange={(event) => setDraft((d) => ({ ...d, recipeSlug: event.target.value }))}
              className={cn(inputClasses, 'py-2 text-sm')}
            >
              <option value="">No saved recipe</option>
              {options.map((f) => (
                <option key={f.slug} value={f.slug}>
                  {f.title}
                </option>
              ))}
            </select>
            <label className="sr-only" htmlFor={`${idBase}-servings`}>
              Servings
            </label>
            <input
              id={`${idBase}-servings`}
              type="number"
              min={1}
              max={MAX_SERVINGS}
              inputMode="numeric"
              placeholder="Servings"
              disabled={!draft.recipeSlug}
              value={draft.servings}
              onChange={(event) => setDraft((d) => ({ ...d, servings: event.target.value }))}
              className={cn(inputClasses, 'w-24 py-2 text-sm')}
            />
          </div>
        )}
        <div className="mt-2 flex gap-2">
          <Button type="submit" size="sm" className="h-8 px-3" disabled={busy}>
            {busy ? 'Saving…' : 'Save'}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-8 px-3"
            onClick={() => {
              setDraft(draftFrom(value))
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
        {value.recipe && (
          <p className="mt-2 font-medium break-words text-ink-900">
            <Link to={`/recipes/${encodeURIComponent(value.recipe.slug)}`} className="hover:text-herb-700 hover:underline">
              {value.recipe.title}
            </Link>
            {value.servings && <span className="ml-1 text-sm font-normal text-ink-600">· {value.servings} servings</span>}
          </p>
        )}
        {value.recipe_unavailable && <p className="mt-2 text-sm text-ink-500 italic">This recipe is no longer available.</p>}
        {value.note && <p className={cn('break-words text-ink-900', value.recipe ? 'mt-1 text-sm' : 'mt-2 font-medium')}>{value.note}</p>}
        <div className="mt-auto flex gap-1 pt-2">
          <button
            type="button"
            onClick={() => {
              setDraft(draftFrom(value))
              onEdit()
            }}
            className="rounded-full px-2.5 py-1 text-xs font-semibold text-herb-700 hover:bg-herb-50"
            aria-label={`Edit ${slot.label.toLowerCase()} for ${dayLabel}`}
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => onSave({ note: '', recipeSlug: '', servings: '' })}
            disabled={busy}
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
        setDraft(draftFrom(undefined))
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
