import { useState } from 'react'
import { Link, useLocation } from 'react-router'
import { addFavorite, ApiError, getFavorites, removeFavorite } from '../lib/api'
import { useAuth } from '../lib/authContext'
import { useApi } from '../lib/useApi'
import { Button } from './ui/Button'
import { Icon } from './ui/Icon'

/** "Save to favorites" toggle for a recipe page. Signed-out visitors get a sign-in link instead. */
export function FavoriteButton({ slug, title }: { slug: string; title: string }) {
  const { state: auth, sessionExpired } = useAuth()
  const location = useLocation()
  const signedIn = auth.status === 'signedIn'
  const favorites = useApi(signedIn ? `favorites:${auth.email}` : null, (signal) => getFavorites(signal))
  const [override, setOverride] = useState<boolean | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  if (auth.status === 'loading') return null
  if (!signedIn) {
    return (
      <p className="text-sm text-ink-600">
        <Link to={`/sign-in?next=${encodeURIComponent(location.pathname)}`} className="font-semibold text-herb-700 hover:underline">
          Sign in
        </Link>{' '}
        to save this recipe to your favorites.
      </p>
    )
  }

  const known = favorites.state.status === 'success' ? favorites.state.data.some((f) => f.slug === slug) : null
  const saved = override ?? known
  if (saved === null) return null // still loading (or failed): don't offer a toggle that might be wrong

  async function toggle() {
    if (auth.status !== 'signedIn') return
    setBusy(true)
    setMessage(null)
    try {
      if (saved) await removeFavorite(slug, auth.csrf)
      else await addFavorite(slug, auth.csrf)
      setOverride(!saved)
      setMessage(saved ? `Removed ${title} from your favorites.` : `Saved ${title} to your favorites.`)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) sessionExpired()
      setMessage(err instanceof ApiError ? err.message : 'That didn\'t work. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button variant={saved ? 'secondary' : 'accent'} size="sm" onClick={toggle} disabled={busy} aria-pressed={saved}>
        <Icon name="heart" className="h-4 w-4" />
        {saved ? 'Saved to favorites' : 'Save to favorites'}
      </Button>
      <p role="status" className="text-sm text-ink-600">
        {message}
      </p>
    </div>
  )
}
