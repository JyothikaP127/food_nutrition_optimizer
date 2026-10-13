import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router'
import { Button } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { PageHeader } from '../components/ui/PageHeader'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/authContext'
import { safeNextPath } from '../lib/redirect'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'

export default function SignInPage() {
  const { state, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const next = safeNextPath(params.get('next'))
  const notice = (location.state as { notice?: string } | null)?.notice
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (state.status === 'signedIn' && !busy) return <Navigate to={next} replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await login(email, password)
      navigate(next, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Signing in failed. Please try again.')
      setBusy(false)
    }
  }

  return (
    <>
      <title>Sign in · Food Intelligence</title>
      <PageHeader eyebrow="Your account" icon="users" title="Sign in" description="Save favorite recipes and keep your meal plans." />
      <Container className="py-10 sm:py-12">
        <form onSubmit={handleSubmit} noValidate className={cn(cardClasses, 'mx-auto max-w-md space-y-5 p-6 sm:p-8')} aria-busy={busy}>
          {notice && (
            <p role="status" className="rounded-xl bg-herb-50 px-4 py-3 text-sm text-herb-900">
              {notice}
            </p>
          )}
          {error && (
            <p role="alert" className="rounded-xl bg-paprika-50 px-4 py-3 text-sm text-paprika-900">
              {error}
            </p>
          )}
          <div>
            <label htmlFor="sign-in-email" className={labelClasses}>
              Email
            </label>
            <input id="sign-in-email" type="email" autoComplete="email" required value={email}
              onChange={(e) => setEmail(e.target.value)} className={cn(inputClasses, 'mt-1.5')} />
          </div>
          <div>
            <label htmlFor="sign-in-password" className={labelClasses}>
              Password
            </label>
            <input id="sign-in-password" type="password" autoComplete="current-password" required value={password}
              onChange={(e) => setPassword(e.target.value)} className={cn(inputClasses, 'mt-1.5')} />
          </div>
          <Button type="submit" variant="accent" className="w-full" disabled={busy || !email || !password}>
            {busy ? 'Signing in…' : 'Sign in'}
          </Button>
          <p className="text-center text-sm text-ink-600">
            New here?{' '}
            <Link to="/register" className="font-semibold text-herb-700 underline-offset-2 hover:underline">
              Create an account
            </Link>
          </p>
        </form>
      </Container>
    </>
  )
}
