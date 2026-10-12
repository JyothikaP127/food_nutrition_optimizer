import { isRouteErrorResponse, useRouteError } from 'react-router'
import { Button, ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { ErrorState } from '../components/ui/States'

/** Shown inside the layout when a page crashes or its code fails to load (e.g. after a redeploy). */
export default function RouteErrorPage() {
  const error = useRouteError()
  if (import.meta.env.DEV) console.error(error)

  const description = isRouteErrorResponse(error)
    ? `The page returned an error (${error.status}).`
    : 'Something went wrong while showing this page. Reloading usually fixes it.'

  return (
    <Container className="py-16">
      <title>Something went wrong · Food Intelligence</title>
      <ErrorState
        title="Something went wrong"
        description={description}
        actions={
          <>
            <Button variant="primary" onClick={() => window.location.reload()}>
              Reload page
            </Button>
            <ButtonLink to="/" variant="secondary" reloadDocument>
              Go home
            </ButtonLink>
          </>
        }
      />
    </Container>
  )
}
