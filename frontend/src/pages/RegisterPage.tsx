import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { Button } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { PageHeader } from '../components/ui/PageHeader'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/authContext'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'

const MIN_PASSWORD = 10

export default function RegisterPage() {
  const { state, register } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (state.status === 'signedIn') return <Navigate to="/account" replace />

  const tooShort = password.length > 0 && password.length < MIN_PASSWORD
  const mismatch = confirm.length > 0 && confirm !== password

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password.length < MIN_PASSWORD || password !== confirm) {
      setError(password !== confirm ? 'The passwords do not match.' : `Use at least ${MIN_PASSWORD} characters.`)
      return
    }
    setError(null)
    setBusy(true)
    try {
      // The server answers the same way whether or not the email is already registered (no account discovery).
      const notice = await register(email, password)
      navigate('/sign-in', { state: { notice } })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Creating the account failed. Please try again.')
      setBusy(false)
    }
  }

  return (
    <>
      <title>Create an account · Food Intelligence</title>
      <PageHeader eyebrow="Your account" icon="users" title="Create an account"
        description="An account keeps your favorite recipes and meal plans. Only your email address is stored." />
      <Container className="py-10 sm:py-12">
        <form onSubmit={handleSubmit} noValidate className={cn(cardClasses, 'mx-auto max-w-md space-y-5 p-6 sm:p-8')} aria-busy={busy}>
          {error && (
            <p role="alert" className="rounded-xl bg-paprika-50 px-4 py-3 text-sm text-paprika-900">
              {error}
            </p>
          )}
          <div>
            <label htmlFor="register-email" className={labelClasses}>
              Email
            </label>
            <input id="register-email" type="email" autoComplete="email" required value={email}
              onChange={(e) => setEmail(e.target.value)} className={cn(inputClasses, 'mt-1.5')} />
          </div>
          <div>
            <label htmlFor="register-password" className={labelClasses}>
              Password
            </label>
            <input id="register-password" type="password" autoComplete="new-password" required minLength={MIN_PASSWORD}
              maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)}
              aria-describedby="register-password-hint" aria-invalid={tooShort}
              className={cn(inputClasses, 'mt-1.5')} />
            <p id="register-password-hint" className={cn('mt-1.5 text-sm', tooShort ? 'text-paprika-700' : 'text-ink-500')}>
              At least {MIN_PASSWORD} characters. A short phrase is easy to remember.
            </p>
          </div>
          <div>
            <label htmlFor="register-confirm" className={labelClasses}>
              Repeat password
            </label>
            <input id="register-confirm" type="password" autoComplete="new-password" required value={confirm}
              onChange={(e) => setConfirm(e.target.value)} aria-invalid={mismatch}
              aria-describedby={mismatch ? 'register-confirm-error' : undefined} className={cn(inputClasses, 'mt-1.5')} />
            {mismatch && (
              <p id="register-confirm-error" className="mt-1.5 text-sm text-paprika-700">
                The passwords do not match.
              </p>
            )}
          </div>
          <Button type="submit" variant="accent" className="w-full" disabled={busy || !email || !password || !confirm}>
            {busy ? 'Creating account…' : 'Create account'}
          </Button>
          <p className="text-center text-sm text-ink-600">
            Already registered?{' '}
            <Link to="/sign-in" className="font-semibold text-herb-700 underline-offset-2 hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      </Container>
    </>
  )
}
