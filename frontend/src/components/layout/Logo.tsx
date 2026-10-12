import { Link } from 'react-router'

export function Logo({ tone = 'dark' }: { tone?: 'dark' | 'light' }) {
  return (
    <Link to="/" className="inline-flex items-center gap-2.5 rounded-lg" aria-label="Food Intelligence home">
      <svg viewBox="0 0 40 40" className="h-9 w-9" aria-hidden="true" focusable="false">
        <circle cx="20" cy="20" r="19" fill="#1f482e" />
        <path d="M10 21h20c0 6.5-4.5 10-10 10s-10-3.5-10-10z" fill="#fffdf8" />
        <path d="M20 19c0-5.5 3-9 9-9 0 5.5-3 9-9 9z" fill="#8fc297" />
        <path d="M19 19c0-4-2.2-6.5-6.5-6.5 0 4 2.2 6.5 6.5 6.5z" fill="#f37a43" />
      </svg>
      <span
        className={
          tone === 'dark'
            ? 'font-display text-xl font-semibold tracking-tight text-ink-900'
            : 'font-display text-xl font-semibold tracking-tight text-white'
        }
      >
        Food Intelligence
      </span>
    </Link>
  )
}
