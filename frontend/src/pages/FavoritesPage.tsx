import { ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { EmptyState } from '../components/ui/States'

export default function FavoritesPage() {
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
        <EmptyState
          illustration={
            <span className="flex h-16 w-16 items-center justify-center rounded-full bg-paprika-50 text-paprika-600">
              <Icon name="heart" className="h-8 w-8" />
            </span>
          }
          title="No saved recipes yet"
          description={
            <>
              <p>When you find a recipe you like, you'll be able to save it here with one tap.</p>
              <p className="mt-2 text-sm text-ink-500">
                Saving favorites becomes available once user accounts are added in a later phase.
              </p>
            </>
          }
          actions={
            <>
              <ButtonLink to="/recipes" variant="accent">
                <Icon name="search" className="h-4 w-4" />
                Find recipes
              </ButtonLink>
              <ButtonLink to="/meal-planner" variant="secondary">
                Plan your week
              </ButtonLink>
            </>
          }
        />
      </Container>
    </>
  )
}
