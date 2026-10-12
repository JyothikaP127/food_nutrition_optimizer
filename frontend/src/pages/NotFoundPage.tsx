import { BowlIllustration } from '../components/illustrations'
import { ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'

export default function NotFoundPage() {
  return (
    <Container className="flex flex-col items-center py-20 text-center sm:py-28">
      <title>Page not found · Food Intelligence</title>
      <BowlIllustration className="w-48" />
      <p className="mt-6 font-display text-6xl font-semibold text-paprika-600">404</p>
      <h1 className="mt-2 font-display text-3xl font-semibold text-ink-900 sm:text-4xl">This page isn't on the menu</h1>
      <p className="mt-3 max-w-md text-lg text-ink-600">
        The page you're looking for doesn't exist or may have moved.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <ButtonLink to="/" variant="primary">
          <Icon name="home" className="h-4 w-4" />
          Go home
        </ButtonLink>
        <ButtonLink to="/recipes" variant="secondary">
          Find recipes
        </ButtonLink>
      </div>
    </Container>
  )
}
