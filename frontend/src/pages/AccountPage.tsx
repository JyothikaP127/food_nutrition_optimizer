import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { SignInPrompt } from '../components/SignInPrompt'
import { Button, ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { PageLoader } from '../components/ui/States'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/authContext'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'

export default function AccountPage() {
  const { state, logout, deleteAccount } = useAuth()
  const navigate = useNavigate()
  const [message, setMessage] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)

  async function handleLogout() {
    setBusy(true)
    try {
      await logout()
      navigate('/', { replace: true })
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : 'Signing out failed. Please try again.')
      setBusy(false)
    }
  }

  async function handleDelete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage(null)
    try {
      await deleteAccount(password)
      navigate('/', { replace: true })
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : 'Deleting the account failed. Please try again.')
      setBusy(false)
    }
  }

  return (
    <>
      <title>Your account · Food Intelligence</title>
      <PageHeader eyebrow="Your account" icon="users" title="Account" description="Manage how you're signed in." />
      <Container className="py-10 sm:py-12">
        {state.status === 'loading' && <PageLoader label="Checking your account…" />}
        {state.status === 'signedOut' && (
          <SignInPrompt title="You're not signed in" description="Sign in to see your account, favorites and meal plans." />
        )}
        {state.status === 'signedIn' && (
          <div className="mx-auto max-w-xl space-y-6">
            {message && (
              <p role="alert" className="rounded-xl bg-paprika-50 px-4 py-3 text-sm text-paprika-900">
                {message}
              </p>
            )}
            <section className={cn(cardClasses, 'p-6')} aria-labelledby="account-signed-in">
              <h2 id="account-signed-in" className="font-display text-xl font-semibold text-ink-900">
                Signed in
              </h2>
              <p className="mt-2 text-ink-700">
                as <span className="font-semibold break-all text-ink-900">{state.email}</span>
              </p>
              <div className="mt-5 flex flex-wrap gap-3">
                <ButtonLink to="/favorites" variant="secondary">
                  <Icon name="heart" className="h-4 w-4" /> Favorites
                </ButtonLink>
                <ButtonLink to="/meal-planner" variant="secondary">
                  <Icon name="calendar" className="h-4 w-4" /> Meal planner
                </ButtonLink>
                <Button variant="primary" onClick={handleLogout} disabled={busy}>
                  Sign out
                </Button>
              </div>
            </section>

            <section className={cn(cardClasses, 'border-paprika-200 p-6')} aria-labelledby="account-delete">
              <h2 id="account-delete" className="font-display text-xl font-semibold text-ink-900">
                Delete account
              </h2>
              <p className="mt-2 text-ink-700">
                This permanently deletes your account, your saved favorites and your meal plans, and signs you out
                everywhere. It can't be undone.
              </p>
              {!confirmDelete ? (
                <Button variant="secondary" className="mt-4" onClick={() => setConfirmDelete(true)}>
                  <Icon name="trash" className="h-4 w-4" /> Delete my account…
                </Button>
              ) : (
                <form onSubmit={handleDelete} className="mt-4 space-y-3">
                  <label htmlFor="delete-password" className={labelClasses}>
                    Confirm with your password
                  </label>
                  <input id="delete-password" type="password" autoComplete="current-password" required value={password}
                    onChange={(e) => setPassword(e.target.value)} className={inputClasses} />
                  <div className="flex flex-wrap gap-3">
                    <Button type="submit" variant="accent" disabled={busy || !password}>
                      Permanently delete
                    </Button>
                    <Button variant="ghost" onClick={() => { setConfirmDelete(false); setPassword('') }}>
                      Cancel
                    </Button>
                  </div>
                </form>
              )}
            </section>
          </div>
        )}
      </Container>
    </>
  )
}
