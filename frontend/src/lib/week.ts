// Small date helpers for the weekly meal planner (weeks start on Monday).

/** Local-date key such as "2026-10-13" (avoids the UTC shift of toISOString). */
export function dateKey(date: Date): string {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function startOfWeek(date: Date): Date {
  const start = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const daysSinceMonday = (start.getDay() + 6) % 7
  start.setDate(start.getDate() - daysSinceMonday)
  return start
}

/** The 7 days of the week `offset` weeks away from the week containing `today`. */
export function weekDays(today: Date, offset: number): Date[] {
  const monday = startOfWeek(today)
  monday.setDate(monday.getDate() + offset * 7)
  return Array.from({ length: 7 }, (_, i) => {
    const day = new Date(monday)
    day.setDate(monday.getDate() + i)
    return day
  })
}

const rangeFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })
const yearFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

export function formatWeekRange(days: Date[]): string {
  return `${rangeFormat.format(days[0])} – ${yearFormat.format(days[days.length - 1])}`
}
