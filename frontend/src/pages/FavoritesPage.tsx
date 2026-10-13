import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { SignInPrompt } from '../components/SignInPrompt'
import { Button, ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { EmptyState, ErrorState, PageLoader } from '../components/ui/States'
import { ApiError, getFavorites, removeFavorite, type SavedRecipe } from '../lib/api'
import { useAuth } from '../lib/authContext'
import { useApi } from '../lib/useApi'
import { cardClasses, cn } from '../lib/styles'

export default function FavoritesPage() {
  const { state: auth, sessionExpired } = useAuth()
  const signedIn = auth.status === 'signedIn'
  const { state, reload } = useApi(signedIn ? `favorites:${auth.email}` : null, (signal) => getFavorites(signal))
  const [removed, setRemoved] = useState<string[]>([])
  const [status, setStatus] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const expired = state.status === 'error' && state.httpStatus === 401
  useEffect(() => {
    if (expired) sessionExpired()
  }, [expired, sessionExpired])

  async function handleRemove(recipe: SavedRecipe) {
    if (auth.status !== 'signedIn') return
    setError(null)
    try {
      await removeFavorite(recipe.slug, auth.csrf)
      setRemoved((list) => [...list, recipe.slug])
      setStatus(`Removed "${recipe.title}" from your favorites.`)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) sessionExpired()
      setError(err instanceof ApiError ? err.message : 'Removing the recipe failed. Please try again.')
    }
  }

  const favorites = state.status === 'success' ? state.data.filter((f) => !removed.includes(f.slug)) : []

  return (
    <>
      <title>Favorites · Food Intelligence</title>
      <PageHeader
        eyebrow="Your collection"
        icon="heart"
        title="Favorites"
        description="Keep the recipes you love in one place so they're easy to cook again."
      />
      <Container className="py-10 sm:py-12">
        <p role="status" className="sr-only">
          {status}
        </p>
        {auth.status === 'loading' && <PageLoader label="Checking your account…" />}
        {auth.status === 'signedOut' && (
          <SignInPrompt title="Sign in to see your favorites" description="Favorites are saved to your account, so they're there on every device." />
        )}
        {signedIn && (state.status === 'loading' || state.status === 'idle') && <PageLoader label="Loading your favorites…" />}
        {signedIn && state.status === 'error' && !expired && (
          <ErrorState
            title="Couldn't load your favorites"
            description={<p>{state.message}</p>}
            actions={
              <Button variant="secondary" onClick={reload}>
                <Icon name="refresh" className="h-4 w-4" /> Try again
              </Button>
            }
          />
        )}
        {signedIn && state.status === 'success' && (
          <>
            {error && (
              <p role="alert" className="mb-6 rounded-xl bg-paprika-50 px-4 py-3 text-sm text-paprika-900">
                {error}
              </p>
            )}
            {status && (
              <p className="mb-6 rounded-xl bg-herb-50 px-4 py-3 text-sm text-herb-900" aria-hidden="true">
                {status}
              </p>
            )}
            {favorites.length === 0 ? (
              <EmptyState
                illustration={
                  <span className="flex h-16 w-16 items-center justify-center rounded-full bg-paprika-50 text-paprika-600">
                    <Icon name="heart" className="h-8 w-8" />
                  </span>
                }
                title="No saved recipes yet"
                description={<p>Open a recipe and choose "Save to favorites" to keep it here.</p>}
                actions={
                  <ButtonLink to="/recipes" variant="accent">
                    <Icon name="search" className="h-4 w-4" /> Find recipes
                  </ButtonLink>
                }
              />
            ) : (
              <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {favorites.map((recipe) => (
                  <li key={recipe.slug} className={cn(cardClasses, 'flex flex-col p-5')}>
                    <h2 className="font-display text-lg font-semibold text-ink-900">
                      <Link to={`/recipes/${encodeURIComponent(recipe.slug)}`} className="hover:text-herb-700 hover:underline">
                        {recipe.title}
                      </Link>
                    </h2>
                    <p className="mt-1 text-sm text-ink-600">
                      {[recipe.cuisine, recipe.course, recipe.total_minutes ? `${recipe.total_minutes} min` : null]
                        .filter(Boolean)
                        .join(' · ') || 'Details on the recipe page'}
                    </p>
                    <div className="mt-4 flex-1" />
                    <Button variant="ghost" size="sm" className="self-start" onClick={() => handleRemove(recipe)}
                      aria-label={`Remove ${recipe.title} from favorites`}>
                      <Icon name="trash" className="h-4 w-4" /> Remove
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </Container>
    </>
  )
}
