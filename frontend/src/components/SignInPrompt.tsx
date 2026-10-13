import { useLocation } from 'react-router'
import { ButtonLink } from './ui/Button'
import { EmptyState } from './ui/States'

/** Shown instead of account-only content when nobody is signed in. Returns here after signing in. */
export function SignInPrompt({ title, description }: { title: string; description: string }) {
  const location = useLocation()
  const next = encodeURIComponent(location.pathname + location.search)
  return (
    <EmptyState
      icon="users"
      title={title}
      description={<p>{description}</p>}
      actions={
        <>
          <ButtonLink to={`/sign-in?next=${next}`} variant="accent">
            Sign in
          </ButtonLink>
          <ButtonLink to="/register" variant="secondary">
            Create an account
          </ButtonLink>
        </>
      }
    />
  )
}
